/*document.addEventListener("DOMContentLoaded", function () {

    const invoiceFileInput = document.getElementById("invoiceFile");
    const sheetInput = document.getElementById("serviceSheet");
    const previewBox = document.getElementById("preview");
    const resultBox = document.getElementById("result");
    const processBtn = document.getElementById("processBtn");

    // =============================
    // PDF PREVIEW
    // =============================
    if (invoiceFileInput && previewBox) {
        invoiceFileInput.addEventListener("change", () => {
            const file = invoiceFileInput.files[0];

            if (file) {
                const url = URL.createObjectURL(file);
                previewBox.innerHTML = `
                    <embed src="${url}" width="100%" height="450px" />
                `;
            }
        });
    }

    // =============================
    // PROCESS INVOICE
    // =============================
    if (processBtn) {
        processBtn.addEventListener("click", async () => {

            if (!resultBox) return;

            resultBox.innerHTML = "<b style='color:blue;'>Processing...</b>";

            const invoice = invoiceFileInput ? invoiceFileInput.files[0] : null;
            const sheet = sheetInput ? sheetInput.files[0] : null;

            if (!invoice) {
                resultBox.innerHTML = "<b style='color:red;'>Please upload an invoice PDF.</b>";
                return;
            }

            if (!sheet) {
                resultBox.innerHTML = "<b style='color:red;'>Please upload the services sheet (.xlsx).</b>";
                return;
            }

            const formData = new FormData();
            formData.append("invoice", invoice);
            formData.append("services_sheet", sheet);

            console.log("Sending request to backend...");

            try {
                const response = await fetch("http://127.0.0.1:5000/process-invoice", {
                    method: "POST",
                    body: formData
                });

                console.log("Response status:", response.status);

                if (!response.ok) {
                    resultBox.innerHTML = `<b style='color:red;'>Server Error: ${response.status}</b>`;
                    return;
                }

                const text = await response.text();
                console.log("Backend response:", text);

                resultBox.innerHTML = text;

            } catch (error) {
                console.error("Fetch error:", error);
                resultBox.innerHTML =
                    "<b style='color:red;'>Error communicating with backend. Check console.</b>";
            }
        });
    }
});
*/

document.addEventListener("DOMContentLoaded", function () {

    // Sidebar navigation
    const menuItems = document.querySelectorAll(".menu li");
    const sections = document.querySelectorAll(".page-section");
    const title = document.getElementById("page-title");

    menuItems.forEach(item => {
        item.addEventListener("click", () => {
            menuItems.forEach(i => i.classList.remove("active"));
            item.classList.add("active");

            const page = item.getAttribute("data-page");
            title.innerText = item.innerText.trim();

            sections.forEach(sec => sec.classList.add("hidden"));
            document.getElementById("page-" + page).classList.remove("hidden");

            if (page === "flagged") loadFlagged();
            if (page === "accepted") loadAccepted();
            if (page === "history") loadHistory();
        });
    });

    // =============================
    // UPLOAD + PREVIEW
    // =============================
    const invoiceFileInput = document.getElementById("invoiceFile");
    const sheetInput = document.getElementById("serviceSheet");
    const previewBox = document.getElementById("preview");
    const resultBox = document.getElementById("result");
    const processBtn = document.getElementById("processBtn");

    if (invoiceFileInput) {
        invoiceFileInput.addEventListener("change", () => {
            const file = invoiceFileInput.files[0];
            if (file) {
                const url = URL.createObjectURL(file);
                previewBox.innerHTML = `<embed src="${url}" width="100%" height="450px" />`;
            }
        });
    }

    if (processBtn) {
        processBtn.addEventListener("click", async () => {

            resultBox.innerHTML = "<b style='color:blue;'>Processing...</b>";

            const invoice = invoiceFileInput.files[0];
            const sheet = sheetInput.files[0];

            if (!invoice || !sheet) {
                resultBox.innerHTML = "<b style='color:red;'>Please upload both files.</b>";
                return;
            }

            const formData = new FormData();
            formData.append("invoice", invoice);
            formData.append("services_sheet", sheet);

            try {
                const response = await fetch("http://127.0.0.1:5000/process-invoice", {
                    method: "POST",
                    body: formData
                });

                const text = await response.text();
                resultBox.innerHTML = text;

            } catch (err) {
                resultBox.innerHTML = "<b style='color:red;'>Backend Error</b>";
            }
        });
    }
});

// =============================
// LOAD FLAGGED
// =============================
async function loadFlagged() {
    const res = await fetch("http://127.0.0.1:5000/history/flagged");
    const data = await res.json();

    let html = "<table class='data-table'><tr><th>Invoice</th><th>Client</th><th>Total</th><th>Expected</th><th>Difference</th><th>Status</th></tr>";

    data.forEach(r => {
        html += `<tr>
                    <td>${r.invoice_number}</td>
                    <td>${r.client}</td>
                    <td>${r.amount}</td>
                    <td>${r.expected}</td>
                    <td style='color:red;'>${r.difference}</td>
                    <td>${r.status}</td>
                 </tr>`;
    });

    html += "</table>";
    document.getElementById("flaggedList").innerHTML = html;
}

// =============================
// LOAD ACCEPTED
// =============================
async function loadAccepted() {
    const res = await fetch("http://127.0.0.1:5000/history/accepted");
    const data = await res.json();

    let html = "<table class='data-table'><tr><th>Invoice</th><th>Client</th><th>Total</th><th>Expected</th><th>Difference</th><th>Status</th></tr>";

    data.forEach(r => {
        html += `<tr>
                    <td>${r.invoice_number}</td>
                    <td>${r.client}</td>
                    <td>${r.amount}</td>
                    <td>${r.expected}</td>
                    <td style='color:green;'>${r.difference}</td>
                    <td>${r.status}</td>
                 </tr>`;
    });

    html += "</table>";
    document.getElementById("acceptedList").innerHTML = html;
}

// =============================
// LOAD HISTORY
// =============================
async function loadHistory() {
    const res = await fetch("http://127.0.0.1:5000/history/all");
    const data = await res.json();

    let html = "<h3>Accepted</h3>";
    html += makeTable(data.accepted);

    html += "<h3>Flagged</h3>";
    html += makeTable(data.flagged);

    document.getElementById("historyList").innerHTML = html;
}

function makeTable(items) {
    if (!items.length) return "<p>No data found.</p>";

    let html =
        "<table class='data-table'><tr><th>Invoice</th><th>Client</th><th>Total</th><th>Expected</th><th>Difference</th><th>Status</th></tr>";

    items.forEach(r => {
        html += `<tr>
                    <td>${r.invoice_number}</td>
                    <td>${r.client}</td>
                    <td>${r.amount}</td>
                    <td>${r.expected}</td>
                    <td>${r.difference}</td>
                    <td>${r.status}</td>
                 </tr>`;
    });

    html += "</table>";
    return html;
}


