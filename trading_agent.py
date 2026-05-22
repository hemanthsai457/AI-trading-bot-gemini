import os
import json
from datetime import datetime, timedelta
import pandas as pd
import pandas_ta as ta
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Alpaca SDK
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import LimitOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

# Google GenAI SDK
from google import genai

# --- 1. Security & Configuration ---
# Load variables from the .env file
load_dotenv()

ALPACA_API_KEY = os.environ.get("ALPACA_API_KEY")
ALPACA_SECRET_KEY = os.environ.get("ALPACA_SECRET_KEY")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
raw_watchlist = os.environ.get("TICKER_WATCHLIST")

# Sanity check for missing keys
if not all([ALPACA_API_KEY, ALPACA_SECRET_KEY, GEMINI_API_KEY, raw_watchlist]):
    raise ValueError("Missing one or more API keys or TICKER_WATCHLIST. Please check your .env file.")

# Convert the comma-separated string from .env into a clean Python list
WATCHLIST = [symbol.strip() for symbol in raw_watchlist.split(",") if symbol.strip()]

# --- 2. Initialize Clients ---
data_client = StockHistoricalDataClient(ALPACA_API_KEY, ALPACA_SECRET_KEY)
trading_client = TradingClient(ALPACA_API_KEY, ALPACA_SECRET_KEY, paper=True) # PAPER=TRUE protects your real money
genai_client = genai.Client(api_key=GEMINI_API_KEY)

# --- 3. Expected AI Output Schema ---
class TradingSignal(BaseModel):
    signal: str = Field(description="Must be exactly 'BUY', 'SELL', or 'HOLD'.")
    confidence_score: float = Field(description="Float between 0.0 and 1.0.")
    reasoning: str = Field(description="Concise technical explanation.")

# --- 4. Data Ingestion & Indicator Calculation ---
def get_market_data(symbol: str) -> dict:
    print(f"Fetching data for {symbol}...")
    # Get last 100 days to ensure enough data for 50-day SMA
    start_dt = datetime.now() - timedelta(days=100)
    
    request_params = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=start_dt
    )
    
    bars = data_client.get_stock_bars(request_params).df
    
    if bars.empty:
        raise ValueError(f"No data returned from Alpaca for {symbol}.")

    # Calculate Technical Indicators using pandas-ta
    bars.ta.rsi(length=14, append=True)
    bars.ta.macd(fast=12, slow=26, signal=9, append=True)
    bars.ta.sma(length=50, append=True)
    
    # Drop NaNs created by the lookback periods
    bars.dropna(inplace=True)
    
    # Extract the most recent day's data
    latest = bars.iloc[-1]
    
    # Format payload for Gemini
    payload = {
        "asset": symbol,
        "date": str(latest.name[1]), # Alpaca multi-index has timestamp at index 1
        "close_price": float(latest['close']),
        "volume": float(latest['volume']),
        "indicators": {
            "RSI_14": float(latest['RSI_14']),
            "MACD": float(latest['MACD_12_26_9']),
            "MACD_Signal": float(latest['MACDs_12_26_9']),
            "SMA_50": float(latest['SMA_50'])
        }
    }
    return payload

# --- 5. AI Analysis Module ---
def get_ai_signal(market_data: dict) -> TradingSignal:
    print("Analyzing data with Gemini...")
    system_instruction = """
    You are an emotionless quantitative trading AI for US Equities. 
    Analyze the provided daily market JSON data and output a structured trading signal.
    Look for standard convergence/divergence patterns, and overbought/oversold conditions (RSI).
    Output strictly in the requested JSON format.
    """

    response = genai_client.models.generate_content(
        model='gemini-2.5-flash',
        contents=json.dumps(market_data, indent=2),
        config={
            "system_instruction": system_instruction,
            "response_mime_type": "application/json",
            "response_schema": TradingSignal,
            "temperature": 0.0, # 0.0 for maximum determinism
        },
    )
    return response.parsed

# --- 6. Execution & Risk Management Guardrails ---
def execute_trade(symbol: str, signal_data: TradingSignal, current_price: float):
    print(f"\n--- AI Decision for {symbol} ---")
    print(f"Action: {signal_data.signal}")
    print(f"Confidence: {signal_data.confidence_score}")
    print(f"Reasoning: {signal_data.reasoning}\n")

    # Guardrail 1: Confidence Threshold
    if signal_data.confidence_score < 0.7:
        print(f"Guardrail block: Confidence too low to execute for {symbol}.")
        return

    # Guardrail 2: Enforce Limit Orders (Never Market Orders)
    if signal_data.signal == "BUY":
        # Calculate a safe limit price (e.g., 0.5% below current close to catch dips)
        limit_price = round(current_price * 0.995, 2)
        qty = 1 # Guardrail 3: Hardcoded max position sizing (1 share for testing)
        
        print(f"Placing LIMIT BUY order for {qty} share(s) of {symbol} at ${limit_price}")
        
        limit_order_data = LimitOrderRequest(
            symbol=symbol,
            limit_price=limit_price,
            notional=None,
            qty=qty,
            side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY
        )
        
        # NOTE: Uncomment the line below to actually send the order to Alpaca Paper Trading
        # trading_client.submit_order(order_data=limit_order_data)
        print(f"Order staged successfully for {symbol} (Uncomment submit_order to execute).")

    elif signal_data.signal == "SELL":
        # Guardrail 4: Ensure you actually own the stock before selling
        try:
            position = trading_client.get_open_position(symbol)
            qty_to_sell = position.qty
            limit_price = round(current_price * 1.005, 2) # Try to sell slightly higher
            
            print(f"Placing LIMIT SELL order for {qty_to_sell} share(s) of {symbol} at ${limit_price}")
            
            limit_order_data = LimitOrderRequest(
                symbol=symbol,
                limit_price=limit_price,
                notional=None,
                qty=qty_to_sell,
                side=OrderSide.SELL,
                time_in_force=TimeInForce.DAY
            )
            
            # NOTE: Uncomment the line below to actually send the order to Alpaca Paper Trading
            # trading_client.submit_order(order_data=limit_order_data)
            print(f"Order staged successfully for {symbol} (Uncomment submit_order to execute).")
        except Exception:
            print(f"Guardrail block: Cannot sell {symbol}. You likely have no open position.")

# --- 7. Main Execution Flow ---
if __name__ == "__main__":
    print(f"=== Starting Engine for Watchlist: {', '.join(WATCHLIST)} ===\n")
    
    for symbol in WATCHLIST:
        print(f"========================================")
        print(f"           Processing {symbol}          ")
        print(f"========================================")
        try:
            # Step A: Fetch Data
            data_payload = get_market_data(symbol)
            print(f"\n--- Data Payload for {symbol} ---")
            print(json.dumps(data_payload, indent=2))
            
            # Step B: Get Signal
            ai_signal = get_ai_signal(data_payload)
            
            # Step C: Execute with Guardrails
            execute_trade(symbol, ai_signal, data_payload["close_price"])
            
        except Exception as e:
            print(f"\nPipeline Failed for {symbol}: {e}")