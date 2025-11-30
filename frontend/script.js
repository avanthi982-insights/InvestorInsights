const backend = "http://127.0.0.1:8000";

// ========== AUTOCOMPLETE ==========

const symbolInput = document.getElementById("symbol");
const autoList = document.getElementById("autocomplete-list");

let timer = null;

symbolInput.addEventListener("input", () => {
    const q = symbolInput.value.trim();
    clearTimeout(timer);

    if (q.length < 1) {
        autoList.innerHTML = "";
        return;
    }

    timer = setTimeout(() => fetchSuggestions(q), 200);
});

function fetchSuggestions(q) {
    fetch(`${backend}/autocomplete?q=${encodeURIComponent(q)}`)
        .then(res => res.json())
        .then(data => {
            autoList.innerHTML = "";
            if (!data.results) return;
            data.results.forEach(item => {
                const li = document.createElement("li");
                li.textContent = `${item.symbol} — ${item.company}`;
                li.onclick = () => {
                    symbolInput.value = item.symbol;
                    autoList.innerHTML = "";
                };
                autoList.appendChild(li);
            });
        })
        .catch(() => {});
}

// ========== GOAL SUGGESTIONS ==========

document.getElementById("suggestBtn").addEventListener("click", () => {
    const amount = document.getElementById("amount").value;
    const expected = document.getElementById("expected").value;
    const years = document.getElementById("years").value;
    const risk = document.getElementById("risk").value;

    fetch(`${backend}/suggest?amount=${amount}&expected=${expected}&years=${years}&risk=${risk}`)
        .then(res => res.json())
        .then(data => {
            if (!data.results || data.results.length === 0) {
                document.getElementById("result").innerHTML = "No stocks match your criteria.";
                return;
            }

            let html = `<h3>Recommended Stocks (${data.count})</h3>`;
            data.results.forEach(stock => {
                html += `
                    <div class="stock-card">
                        <b>${stock.symbol}</b> — ${stock.company}<br>
                        Credibility: ${stock.credibility ?? 'N/A'}<br>
                        CAGR 5Y: ${stock.cagr_5y ?? 'N/A'}<br>
                        PE: ${stock.pe_ratio ?? 'N/A'}
                    </div>
                `;
            });

            document.getElementById("result").innerHTML = html;
        })
        .catch(err => {
            document.getElementById("result").innerHTML = "Error fetching suggestions!";
        });
});

// ========== PORTFOLIO REPORT ==========

document.getElementById("portfolioBtn").addEventListener("click", () => {
    const symbol = document.getElementById("symbol").value;
    const buy_date = document.getElementById("buy_date").value;
    const qty = document.getElementById("quantity").value;

    if (!symbol || !buy_date || !qty) {
        document.getElementById("result").innerHTML = "Please fill symbol, buy date and quantity.";
        return;
    }

    fetch(`${backend}/portfolio?name=${encodeURIComponent(symbol)}&qty=${encodeURIComponent(qty)}&buy_date=${encodeURIComponent(buy_date)}`)
        .then(res => res.json())
        .then(data => {
            if (data.detail) {
                document.getElementById("result").innerHTML = data.detail;
                return;
            }

            document.getElementById("result").innerHTML = `
                <h3>Portfolio Summary</h3>
                <b>Buy Price (Auto):</b> ₹${data.buy_price_auto}<br>
                <b>Buy Price Date Used:</b> ${data.buy_price_date_used || ''}<br>
                <b>Current Price:</b> ₹${data.current_price}<br>
                <b>Total Invested:</b> ₹${data.total_invested}<br>
                <b>Current Value:</b> ₹${data.current_value}<br>
                <b>Profit/Loss:</b> ₹${data.profit_loss}<br>
                <b>CAGR:</b> ${data.cagr_since_buy !== null ? (data.cagr_since_buy * 100).toFixed(2) + '%' : 'N/A'}<br>
            `;
        })
        .catch(err => {
            document.getElementById("result").innerHTML = "Error fetching portfolio!";
        });
});
