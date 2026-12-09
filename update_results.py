"""Atualiza resultados e amplia gradualmente o histórico até 1000 concursos."""
import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://servicebus2.caixa.gov.br/portaldeloterias/api/"
MODES = {"duplasena": 6, "lotofacil": 15, "megasena": 6, "quina": 5, "timemania": 7}
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36", "Accept": "application/json, text/plain, */*", "Accept-Language": "pt-BR,pt;q=0.9", "Referer": "https://loterias.caixa.gov.br/"}

def fetch(mode, number=None):
    suffix = mode + ("/" + str(number) if number is not None else "")
    urls = [
        BASE + suffix,
        "https://servicebus.caixa.gov.br/portaldeloterias/api/" + suffix,
    ]
    errors = []
    for url in urls:
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=25) as response:
                    return json.load(response)
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as exc:
                errors.append(str(exc))
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403, 404):
                    break
                time.sleep(1 + attempt * 2)
    # Espelho público com o mesmo formato JSON da CAIXA; não inventar resultados.
    mirror = "https://raw.githubusercontent.com/maickon/free-apiloterias/master/database/" + mode + "/" + ("_ultimo" if number is None else str(number)) + ".json"
    try:
        req = urllib.request.Request(mirror, headers={"User-Agent": "loterias-results-updater/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=25) as response:
            data = json.load(response)
        if not isinstance(data, dict) or not isinstance(data.get("numero"), int):
            raise ValueError("Formato inválido no espelho")
        print("Aviso:", mode, "obtido do espelho GitHub; concurso", data["numero"], flush=True)
        return data
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        errors.append("espelho GitHub: " + str(exc))
    raise RuntimeError("Fontes indisponíveis para " + mode + ": " + "; ".join(errors[-3:]))

def valid(row, count):
    return (isinstance(row, dict) and isinstance(row.get("numero"), int)
            and isinstance(row.get("listaDezenas"), list)
            and len(row["listaDezenas"]) == count)

def run_mode(mode, count):
    path = Path("data") / (mode + ".json")
    previous = []
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8")).get("results", [])
        except (ValueError, OSError):
            pass
    by_number = {r["numero"]: r for r in previous if valid(r, count)}
    latest = fetch(mode)
    if not valid(latest, count):
        raise RuntimeError("Resposta inesperada para " + mode)
    if by_number and latest["numero"] < max(by_number):
        print("Aviso:", mode, "espelho atrasado; mantendo concurso mais novo", max(by_number), flush=True)
    by_number[latest["numero"]] = latest
    print(mode, "último concurso:", latest["numero"], flush=True)
    backfilled = 0
    for number in range(latest["numero"] - 1, max(0, latest["numero"] - 1000), -1):
        if number in by_number:
            continue
        try:
            row = fetch(mode, number)
            if valid(row, count):
                by_number[number] = row
        except Exception as exc:
            print(mode, number, "falhou:", exc)
        backfilled += 1
        if backfilled >= 35:
            break
        time.sleep(0.1)
    selected = [by_number[n] for n in sorted(by_number, reverse=True) ][:1000]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(),
                               "results": selected}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    print(mode, len(selected), "concursos")

def main():
    failures = []
    for mode, count in MODES.items():
        try:
            run_mode(mode, count)
        except Exception as exc:
            failures.append(mode)
            print("Erro em", mode, str(exc))
    if failures:
        print("Modalidades sem atualização:", ", ".join(failures), flush=True)
    if len(failures) == len(MODES):
        raise RuntimeError("Nenhuma modalidade atualizada")

if __name__ == "__main__":
    main()
