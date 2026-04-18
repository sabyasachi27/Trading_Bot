#!/bin/bash

# Trading Bot Startup Script

echo "🚀 Starting Trading Bot..."
echo ""

cd backend

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies..."
pip install -q -r requirements.txt

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "⚠️  Warning: .env file not found!"
    echo "📝 Creating from .env.example..."
    cp .env.example .env
    echo "❌ Please edit .env with your Dhan API credentials before running."
    exit 1
fi

# Start the application
echo "🌐 Starting server on http://localhost:8000"
echo "📊 Dashboard: http://localhost:8000"
echo "📖 API Docs: http://localhost:8000/docs"
echo ""

python main.py
