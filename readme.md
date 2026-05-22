Gemini Quant Trading Agent 🤖📈
A robust, production-grade automated trading script that hooks up real-time market data to an AI "brain." The project utilizes Alpaca for market data ingestion and paper-trading execution, pandas-ta for offline mathematical indicator logic, and Google's Gemini 2.5 Flash via structured Pydantic outputs to generate emotionless, technical trading signals.

Built to be completely cost-efficient ($0.00 to run) using the free tiers of both Alpaca and Google AI Studio.

📁 Project Files
To set up your environment, create the following three files in your project's root folder and copy the respective code into each.

1. .env
(Do not commit this file to Git. This stores your private keys and your dynamic watchlist.)

Plaintext
ALPACA_API_KEY=your_alpaca_api_key_id_here
ALPACA_SECRET_KEY=your_alpaca_secret_key_here
GEMINI_API_KEY=your_gemini_api_key_here
TICKER_WATCHLIST=your_stock_tickers

2. .gitignore
(Commit this file to Git. It prevents Git from tracking your secrets and caches.)

Plaintext
# Secrets and environment variables
.env

# Python caching artifacts
__pycache__/
*.pyc
.DS_Store
3. trading_agent.py
(This is your main execution engine. It reads the .env file, evaluates the assets, and pushes tickets to Alpaca.)

🚀 Getting Started
1. Prerequisites & Installation
Ensure you have Python 3.10+ installed. Install the verified dependencies via terminal:

Bash
pip install alpaca-py pandas pandas-ta google-genai pydantic python-dotenv
2. Set Up Environment Variables
Once you have created your .env file as shown above, populate it with your free API keys from the Alpaca Paper Trading Dashboard and Google AI Studio.

3. Usage
By default, the script runs in Dry-Run / Simulation mode—printing the technical indicators, the AI's logic, and the structural order details directly to your terminal without submitting live tickets.

To execute the engine, run:

Bash
python trading_agent.py
🔄 Turning On Live Paper Trading
To allow the script to actually place mock limit orders inside your $100,000 Alpaca Sandbox account, open trading_agent.py, navigate to the execute_trade function, and uncomment the trading_client.submit_order(order_data=limit_order_data) lines under both the BUY and SELL conditions.

🛡️ Risk Management Guardrails
The underlying Python execution architecture enforces strict rules that the AI cannot override:

Confidence Check: Blocks any AI trade signal if the model's self-evaluated confidence_score is less than 70% (0.7).

Slippage Mitigation: Completely forbids volatile "Market Orders." Orders are converted to "Limit Orders" pegged 0.5% below the closing price to optimize entries on micro-dips.

Inventory Safeguard: Before attempting a SELL instruction, the script pings the active Alpaca position registry. If you don't structurally own the asset, the order drops instantly to prevent accidental naked short-selling.