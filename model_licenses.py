import json
import sys
from urllib.parse import quote

import httpx

MODELS = ("k2-fsa/OmniVoice", "eustlb/higgs-audio-v2-tokenizer")


def review(client, ask=input):
    for model in MODELS:
        response = client.get(f"/models/licenses/details/{quote(model, safe='/')}")
        response.raise_for_status()
        details = response.json()
        state = details["acceptance"]
        if state["accepted"]:
            print(f"{model}: onay zaten mevcut.")
            continue
        print(f"\n{model} lisans bilgileri:")
        print(json.dumps(details["info"], ensure_ascii=False, indent=2))
        print("Bağlantılardaki koşulları ve bileşenlerin haklarını inceleyin. "
              "Onay, ticari kullanım hakkı vermez.")
        if ask("Koşulları incelediniz ve gerekli haklara sahip misiniz? (evet/hayır): ").strip().lower() != "evet":
            print("Onay verilmedi; bu model kullanılamaz.")
            return 1
        response = client.post("/models/licenses/accept", json={
            "repo_id": model, "fingerprint": state["fingerprint"], "accepted": True
        })
        response.raise_for_status()
        print(f"{model}: onay kaydedildi.")
    return 0


def main():
    try:
        with httpx.Client(base_url="http://127.0.0.1:3900", timeout=10, trust_env=False) as client:
            return review(client)
    except (httpx.HTTPError, KeyError, ValueError, EOFError) as exc:
        print(f"Lisans işlemi tamamlanamadı: {exc}. Önce uygulamayı başlatın.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
