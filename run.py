"""개발 서버 실행: python run.py → http://127.0.0.1:5001

포트 5000은 macOS의 AirPlay 수신 기능이 쓰고 있는 경우가 많아 5001을 씁니다.
"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=True)
