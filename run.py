"""Start the web app at http://127.0.0.1:5000"""
from app import create_app

if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
