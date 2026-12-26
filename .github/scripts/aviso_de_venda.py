"""Comenta no PR de avisos quando uma passagem nova é confirmada no site.

O PR de avisos é o PR aberto do ramo RAMO. Valem as compras confirmadas depois que ele foi aberto.
Cada compra avisada deixa uma marca escondida no comentário, e é por ela que o script sabe o que já avisou.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

RAMO = "claude/project-thread-ljxn5e"
BANCO = "https://ikrfrftwfofmucrkbalu.supabase.co/rest/v1/publico_passageiros"
CHAVE_PUBLICA = "sb_publishable_NO7SPnTYTXC_2pD1uL3V1A_AzuDqy9b"  # a mesma que o site entrega ao navegador
REPO = os.environ["GITHUB_REPOSITORY"]
ROBO = "github-actions[bot]"  # o repositório é público: marca escrita por outra pessoa não vale
BRASILIA = timezone(timedelta(hours=-3))


def pede(url, cabecalhos, corpo=None, tentativas=1):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    for n in range(1, tentativas + 1):
        try:
            req = urllib.request.Request(url, data=dados, headers=cabecalhos)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except (OSError, ValueError):
            if n == tentativas:
                raise
            time.sleep(20)


def github(caminho, corpo=None):
    return pede(
        f"https://api.github.com/repos/{REPO}/{caminho}",
        {
            "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
        corpo,
    )


def marcas_do_robo(numero):
    marcas, pagina = set(), 1
    while True:
        lote = github(f"issues/{numero}/comments?per_page=100&page={pagina}")
        for c in lote:
            if c["user"]["login"] == ROBO:
                marcas.update(re.findall(r"<!-- (venda|erro):(\S+) -->", c["body"]))
        if len(lote) < 100:
            return marcas
        pagina += 1


def main():
    dono = REPO.split("/")[0]
    abertos = github("pulls?" + urllib.parse.urlencode({"state": "open", "head": f"{dono}:{RAMO}"}))
    if not abertos:
        print("Nenhum PR de avisos aberto.")
        return
    pr = abertos[0]
    marcas = marcas_do_robo(pr["number"])
    desde = os.environ.get("DESDE") or pr["created_at"]

    filtro = urllib.parse.urlencode(
        {"select": "cidade,conferido_em", "conferido_em": f"gt.{desde}", "order": "conferido_em.asc"}
    )
    try:
        vendas = pede(f"{BANCO}?{filtro}", {"apikey": CHAVE_PUBLICA}, tentativas=4)
    except (OSError, ValueError) as e:
        # um aviso por dia basta: o site pode ficar fora do ar por horas
        hoje = datetime.now(BRASILIA).strftime("%Y-%m-%d")
        print(f"Não consegui ler as passagens: {e}")
        if ("erro", hoje) not in marcas:
            texto = f"**Aviso de venda com problema**\n\nNão consegui ler as passagens do site: `{e}`"
            github(f"issues/{pr['number']}/comments", {"body": f"{texto}\n<!-- erro:{hoje} -->"})
        return

    novas = [v for v in vendas if ("venda", v["conferido_em"]) not in marcas]
    if not novas:
        print("Nenhuma compra nova.")
        return
    linhas = []
    for v in novas:
        hora = datetime.fromisoformat(v["conferido_em"]).astimezone(BRASILIA).strftime("%d/%m/%Y às %Hh%M")
        linhas.append(f"- {v['cidade']}, {hora} <!-- venda:{v['conferido_em']} -->")
    titulo = "Passagem nova no site" if len(novas) == 1 else f"{len(novas)} passagens novas no site"
    github(f"issues/{pr['number']}/comments", {"body": f"**{titulo}**\n\n" + "\n".join(linhas)})
    print(titulo)


if __name__ == "__main__":
    sys.exit(main())
