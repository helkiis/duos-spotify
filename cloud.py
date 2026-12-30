#!/usr/bin/env python3
# Remélange les duos de la playlist quand une écoute est finie.
# Lancé par GitHub Actions. Lit state.json et refresh.txt dans le dossier courant.
import json, os, random, time, urllib.error, urllib.parse, urllib.request

API = "https://api.spotify.com/v1"


def requete(methode, url, token=None, data=None, form=None):
    headers, body = {}, None
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    for essai in range(6):
        req = urllib.request.Request(url, data=body, headers=headers, method=methode)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                txt = r.read().decode()
                return json.loads(txt) if txt.strip() else {}
        except urllib.error.HTTPError as e:
            if (e.code == 429 or e.code >= 500) and essai < 5:
                time.sleep(int(e.headers.get("Retry-After") or 2) + 1)
                continue
            raise SystemExit(f"Erreur Spotify {e.code} : {e.read().decode(errors='replace')[:300]}")
    raise SystemExit("Spotify ne répond pas.")


def nb_sons(token, pid):
    n, url = 0, f"{API}/playlists/{pid}/items?limit=50"
    while url:
        r = requete("GET", url, token)
        n += len(r.get("items", []))
        url = r.get("next")
    return n


def trouver_playlist(token, nom):
    """Cherche dans tes playlists celle qui porte ce nom (utile si tu la recrées)."""
    url = f"{API}/me/playlists?limit=50"
    while url:
        r = requete("GET", url, token)
        for p in r.get("items") or []:
            if p and (p.get("name") or "").strip().lower() == nom.strip().lower():
                return p["id"]
        url = r.get("next")
    return None


def melanger(token, pid, n):
    nb_duos = n // 2
    tailles = [2] * nb_duos
    cible = list(range(nb_duos))
    while nb_duos > 1 and cible == list(range(nb_duos)):
        random.shuffle(cible)
    if n % 2:  # un son seul à la fin ne bouge pas
        tailles.append(1)
        cible.append(nb_duos)
    cur = list(range(len(tailles)))
    for i, bloc in enumerate(cible):
        j = cur.index(bloc)
        if j == i:
            continue
        requete("PUT", f"{API}/playlists/{pid}/items", token, data={
            "range_start": sum(tailles[c] for c in cur[:j]),
            "insert_before": sum(tailles[c] for c in cur[:i]),
            "range_length": tailles[bloc]})
        cur.insert(i, cur.pop(j))


def main():
    with open("state.json", encoding="utf-8") as f:
        etat = json.load(f)
    original = json.dumps(etat, sort_keys=True)
    with open("refresh.txt", encoding="utf-8") as f:
        refresh = f.read().strip()
    r = requete("POST", "https://accounts.spotify.com/api/token", form={
        "grant_type": "refresh_token", "refresh_token": refresh,
        "client_id": etat["client_id"]})
    if r.get("refresh_token") and r["refresh_token"] != refresh:
        with open("refresh.txt", "w", encoding="utf-8") as f:
            f.write(r["refresh_token"])
        open("token_change", "w").close()
    token = r["access_token"]
    try:
        nouvel_id = trouver_playlist(token, etat["playlist"]["nom"])
    except SystemExit as e:
        print(f"Recherche de la playlist impossible : {e}")
        nouvel_id = None
    if nouvel_id and nouvel_id != etat["playlist"]["id"]:
        print(f"Nouvelle playlist « {etat['playlist']['nom']} » trouvée : {nouvel_id}")
        etat["playlist"]["id"] = nouvel_id
        etat["ecoute"] = False
    pid = etat["playlist"]["id"]
    if os.environ.get("FORCER") == "1":
        n = nb_sons(token, pid)
        if n >= 4:
            melanger(token, pid, n)
            etat["dernier_melange"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
            print(f"Mélange demandé : playlist remélangée ({n // 2} duos).")
        ctx = None
    else:
        ctx = (requete("GET", f"{API}/me/player", token).get("context") or {}).get("uri") or ""
    if ctx is None:
        pass
    elif ctx.endswith(":" + pid):
        etat["ecoute"] = True
        print("Playlist en cours d'écoute.")
    elif etat.get("ecoute"):
        n = nb_sons(token, pid)
        if n >= 4:
            melanger(token, pid, n)
            etat["dernier_melange"] = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
            print(f"Écoute finie : playlist remélangée ({n // 2} duos).")
        etat["ecoute"] = False
    else:
        print("Rien à faire.")
    if json.dumps(etat, sort_keys=True) != original:
        with open("state.json", "w", encoding="utf-8") as f:
            json.dump(etat, f, indent=2, ensure_ascii=False)
            f.write("\n")


if __name__ == "__main__":
    main()
