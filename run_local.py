import os
import subprocess
import sys
import time

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

SERVICES = [
    ("MockMail (bên thứ ba)", "services.mail_provider", 9000),
    ("User Service (Auth)", "services.user_service", 8001),
    ("Wallet Service", "services.wallet_service", 8002),
    ("Notification Service", "services.notification_service", 8003),
    ("Transfer Service", "services.transfer_service", 8004),
    ("API Gateway", "services.gateway", 8000),
]


def main() -> None:
    if not os.path.exists(os.path.join(ROOT_DIR, "keys", "public_key.pem")):
        subprocess.run([sys.executable, os.path.join(ROOT_DIR, "scripts", "generate_keys.py")], check=True)
    if not os.path.exists(os.path.join(ROOT_DIR, "data", "user_service", "user_service.db")):
        subprocess.run([sys.executable, os.path.join(ROOT_DIR, "reset_db.py")], check=True)
    processes = []
    try:
        for name, module, port in SERVICES:
            env = {**os.environ, "PORT": str(port)}
            processes.append(subprocess.Popen([sys.executable, "-m", module], cwd=ROOT_DIR, env=env))
            print(f"  {name:<24} http://127.0.0.1:{port}/docs")
            time.sleep(0.7)
        print("\nMở http://localhost:8000 (web) và http://localhost:9000/inbox (hộp thư OTP). Ctrl+C để dừng.\n")
        for p in processes:
            p.wait()
    except KeyboardInterrupt:
        print("\nĐang dừng các service...")
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait()


if __name__ == "__main__":
    main()
