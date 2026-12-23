"""Run the development server: python -m app"""
from .main import create_app

if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(__import__("os").getenv("PORT", "5000")))
