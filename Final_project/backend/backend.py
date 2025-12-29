import os
import json
import psycopg2
import pandas as pd
from flask import Flask, request, jsonify, make_response
from sentence_transformers import SentenceTransformer
import google.generativeai as genai
from pypdf import PdfReader
from datetime import datetime
import faiss
from flask import Response
from flask_cors import CORS
app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}},
     allow_headers=["Content-Type"],
     supports_credentials=True)

INVOICE_HISTORY = {
    "accepted": [],
    "flagged": []
}

FAISS_DIM = 384
faiss_index = faiss.IndexFlatL2(FAISS_DIM)
stored_chunks = []

GEN_AI_KEY = "AIzaSyDV4sdoRos7PrkMEDFefPsG31qE46LAWco"
genai.configure(api_key=GEN_AI_KEY)

DB = {
    "host": "localhost",
    "port": 5432,
    "database": "invoice_ai",
    "user": "postgres",
    "password": "Jathin1325"
}

embed_model = SentenceTransformer("all-MiniLM-L6-v2")
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

def db_conn():
    return psycopg2.connect(**DB)

def embed(text):
    return embed_model.encode([text])[0]

def extract_text_from_pdf(path):
    reader = PdfReader(path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)

def client_exists(name):
    try:
        conn = db_conn()
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM clients WHERE LOWER(client_name)=LOWER(%s)", (name,))
        result = cur.fetchone()
        cur.close()
        conn.close()
        return True if result else False
    except Exception as e:
        return f"DB ERROR: {str(e)}"

def rag_search(query, k=5):
    global stored_chunks, faiss_index
    if len(stored_chunks) == 0:
        return "No RAG data loaded."
    q = embed(query).reshape(1, -1)
    _, I = faiss_index.search(q, k)
    return "\n".join(stored_chunks[idx] for idx in I[0] if idx < len(stored_chunks))

def extract_invoice_fields(text):
    prompt = f"""
Extract invoice fields in clean key:value format:

Invoice Number: <value>
PO Number: <value>
Client Name: <value>
Invoice Date: <value>

Services:
- Service: <name> | Qty: <qty> | Rate: <rate> | Amount: <amount>

Service Start Date: <value>
Service End Date: <value>
Duration: <value>

Total Invoice Amount: <value>
Currency: <value>

Do NOT output JSON.

INVOICE TEXT:
{text}
"""
    model = genai.GenerativeModel("gemini-2.5-flash")
    result = model.generate_content(prompt)
    return result.text

def extract_value_from_text(block, key):
    for line in block.split("\n"):
        if line.lower().startswith(key.lower()):
            return line.split(":", 1)[1].strip()
    return ""

def parse_services_from_fields(text):
    services = []
    for line in text.split("\n"):
        if line.startswith("- Service:"):
            try:
                part = line.replace("- Service:", "").strip()
                name, qty, rate, *_ = part.split("|")
                services.append({
                    "service": name.strip(),
                    "qty": float(qty.replace("Qty:", "").strip()),
                    "rate": float(rate.replace("Rate:", "").replace("$", "").replace(",", "").strip())
                })
            except:
                continue
    return services

def get_expected_price_for_service(service_name):
    conn = db_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT pr.price 
        FROM pricing_rules pr
        JOIN services s ON s.id = pr.service_id
        WHERE LOWER(s.service_name)=LOWER(%s)
        LIMIT 1
    """, (service_name,))
    row = cur.fetchone()

    if row:
        cur.close()
        conn.close()
        return float(row[0]), service_name, "EXACT MATCH"

    embedding = embed(service_name).reshape(1, -1)
    _, I = faiss_index.search(embedding, 1)
    matched_name = stored_chunks[I[0][0]]

    cur.execute("""
        SELECT pr.price 
        FROM pricing_rules pr
        JOIN services s ON s.id = pr.service_id
        WHERE LOWER(s.service_name)=LOWER(%s)
        LIMIT 1
    """, (matched_name,))
    row = cur.fetchone()

    cur.close()
    conn.close()

    if row:
        return float(row[0]), matched_name, "FAISS MATCH"
    return None, None, "NO MATCH"

def compute_expected_total(services):
    total = 0.0
    breakdown = []

    for svc in services:
        expected, match_name, match_type = get_expected_price_for_service(svc["service"])
        unit_price = expected if expected else svc["rate"]
        line_total = svc["qty"] * unit_price

        breakdown.append(
            f"{svc['service']} → Matched: {match_name} ({match_type}) | "
            f"Unit Price: {unit_price} | Qty: {svc['qty']} | Line Total: {line_total}"
        )
        total += line_total

    return total, "\n".join(breakdown)

def analyze_service(fields, rag_text):
    prompt = f"""
Using invoice fields + pricing context, produce clean analysis.

STRICT RULES:
- Do not hallucinate.
- Must match services in database.
- Keep output stable.

Predicted Service Category: <value>
Bundled: <True/False>
Expected Price: <value>

Fields:
{fields}

RAG:
{rag_text}
    """

    model = genai.GenerativeModel("gemini-2.5-flash")
    return model.generate_content(prompt).text

@app.route('/process-invoice', methods=['OPTIONS'])
def process_invoice_options():
    response = make_response("")
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    response.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
    return response

@app.post("/process-invoice")
def api_process_invoice():
    invoice = request.files.get("invoice")
    sheet = request.files.get("services_sheet")

    if not invoice or not sheet:
        return "Missing invoice or sheet", 400

    invoice_path = "invoice_temp.pdf"
    invoice.save(invoice_path)

    sheet_path = "services.xlsx"
    sheet.save(sheet_path)

    text = extract_text_from_pdf(invoice_path)
    fields = extract_invoice_fields(text)
    services = parse_services_from_fields(fields)

    expected_total, breakdown = compute_expected_total(services)

    actual_total_raw = extract_value_from_text(fields, "Total Invoice Amount") or "0"
    actual_total = float(actual_total_raw.replace("$", "").replace(",", ""))

    difference = actual_total - expected_total
    status = "ACCEPTED" if abs(difference) < 1 else "REJECTED"

    record = {
        "invoice_number": extract_value_from_text(fields, "Invoice Number"),
        "client": extract_value_from_text(fields, "Client Name"),
        "amount": actual_total,
        "expected": expected_total,
        "difference": difference,
        "status": status,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    if status == "ACCEPTED":
        INVOICE_HISTORY["accepted"].append(record)
    else:
        INVOICE_HISTORY["flagged"].append(record)

    rag_text = rag_search(fields)
    analysis = analyze_service(fields, rag_text)

    html = f"""
<h3>Extracted Invoice Fields</h3>
<pre>{fields}</pre>

<h3>Expected Total</h3>
<pre>{expected_total:.2f}</pre>

<h3>Difference</h3>
<pre>{difference:.2f} → {status}</pre>

<h3>Service Breakdown</h3>
<pre>{breakdown}</pre>

<h3>RAG Context</h3>
<pre>{rag_text}</pre>

<h3>Pricing Analysis</h3>
<pre>{analysis}</pre>
"""
    response = make_response(html)
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    return response

def ingest_rag_data():
    global stored_chunks, faiss_index

    conn = db_conn()
    cur = conn.cursor()
    cur.execute("SELECT service_name FROM services")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    text_chunks = [r[0] for r in rows]
    embeddings = embed_model.encode(text_chunks, convert_to_numpy=True)

    faiss_index.add(embeddings)
    stored_chunks.extend(text_chunks)

    print(f"Loaded {len(stored_chunks)} RAG chunks.")

@app.get("/history/accepted")
def get_accepted():
    response = make_response(jsonify(INVOICE_HISTORY["accepted"]))
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response

@app.get("/history/flagged")
def get_flagged():
    response = make_response(jsonify(INVOICE_HISTORY["flagged"]))
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response

@app.get("/history/all")
def get_all_history():
    response = make_response(jsonify({
        "accepted": INVOICE_HISTORY["accepted"],
        "flagged": INVOICE_HISTORY["flagged"]
    }))
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response

if __name__ == "__main__":
    print("Loading FAISS + DB services...")
    ingest_rag_data()
    print("Backend running → http://127.0.0.1:5000")
    app.run(port=5000, debug=True)
