import base64
from time import sleep
from datetime import datetime, date
import requests
import urllib.parse


class auth():

    def __init__(self, api_key, email, print_error=True):
        self.api_key = api_key
        self.email = email
        self.base_url = "https://api.sieg.com"
        self.print_error = print_error

    def _build_url(self, endpoint):
        params = urllib.parse.urlencode({
            "api_key": self.api_key,
            "email": self.email,
        })
        return f"{self.base_url}/{endpoint}?{params}"

    def request(self, endpoint, body):
        url = self._build_url(endpoint)
        headers = {"Content-Type": "application/json"}
        limite = 20
        tentativas = 0

        while True:
            try:
                response = requests.post(url, json=body, headers=headers)
            except Exception as e:
                tentativas += 1
                if self.print_error:
                    print(f"Erro na requisição ({tentativas}/{limite}): {e}")
                if tentativas >= limite:
                    return None
                sleep(30)
                continue

            if response.status_code == 200:
                return response
            elif response.status_code == 404 and response.text == '["Nenhum arquivo XML localizado."]':
                return response
            elif response.status_code == 504:
                return response
            else:
                tentativas += 1
                if self.print_error:
                    print(
                        f"Erro {response.status_code} em {endpoint} "
                        f"({tentativas}/{limite}): {response.text[:200]}"
                    )
                if tentativas >= limite:
                    return None
                sleep(30)


class xmls(auth):

    XML_TYPES = {
        "NFe": 1,
        "CTe": 2,
        "NFSe": 3,
        "NFCe": 4,
        "CFe": 5,
    }

    def _fmt_date(self, d, end_of_day=False):
        """Converte datetime, date ou str YYYY-MM-DD para string ISO 8601."""
        if isinstance(d, datetime):
            return d.isoformat()
        if isinstance(d, date):
            time_part = "23:59:59" if end_of_day else "00:00:00"
            return f"{d.isoformat()}T{time_part}"
        s = str(d)
        if len(s) == 10:
            time_part = "23:59:59" if end_of_day else "00:00:00"
            return f"{s}T{time_part}"
        return s

    def contar(self, date_start, date_end, **kwargs):
        """
        Conta XMLs disponíveis no período informado.

        Args:
            date_start (datetime | date | str): Data inicial (YYYY-MM-DD ou objeto date/datetime).
            date_end   (datetime | date | str): Data final   (YYYY-MM-DD ou objeto date/datetime).
            **kwargs: Filtros opcionais repassados ao body, ex.:
                - CnpjEmit (str): CNPJ do emitente
                - CnpjDest (str): CNPJ do destinatário
                - CnpjTom  (str): CNPJ do tomador (NFSe)
                - CnpjRem  (str): CNPJ do remetente (CTe)

        Returns:
            dict: Contagem por tipo, ex.: {"NFe": 10, "CTe": 2, "NFCe": 0, "CFe": 0, "NFSe": 0}
                  Retorna {} em caso de falha.

        Exemplo:
            contagem = client.contar("2025-01-01", "2025-01-31")
            print(contagem)  # {"NFe": 150, "CTe": 5, ...}
        """
        if not self.api_key or not self.email:
            print("api_key e email são obrigatórios")
            return {}

        body = {
            "DataEmissaoInicio": self._fmt_date(date_start),
            "DataEmissaoFim": self._fmt_date(date_end, end_of_day=True),
        }
        body.update(kwargs)

        response = self.request("ContarXmls", body)

        if response and response.status_code == 200:
            return response.json()
        return {}

    def baixar(self, date_start, date_end, xml_type, downloadevent=False, take=None, skip=None, decode=False, **kwargs):
        """
        Baixa XMLs de um tipo específico no período informado.

        Args:
            date_start    (datetime | date | str): Data inicial.
            date_end      (datetime | date | str): Data final.
            xml_type      (str | int): Tipo do XML. Aceita nome ("NFe", "CTe", "NFSe", "NFCe", "CFe")
                                       ou número inteiro (1–5).
            downloadevent (bool): Se True, baixa eventos/cancelamentos.  Padrão: False.
            take          (int):  Quantidade de registros a retornar (paginação). Padrão: None (sem limite).
            skip          (int):  Quantidade de registros a pular    (paginação). Padrão: None.
            decode        (bool): Se True, retorna lista de bytes (base64 decodificado).
                                  Se False (padrão), retorna lista de strings base64 brutas.
            **kwargs: Filtros opcionais repassados ao body, ex.:
                - CnpjEmit (str): CNPJ do emitente
                - CnpjDest (str): CNPJ do destinatário
                - CnpjTom  (str): CNPJ do tomador (NFSe)
                - CnpjRem  (str): CNPJ do remetente (CTe)

        Returns:
            list[str]:   Lista de strings base64 quando decode=False (padrão).
            list[bytes]: Lista de bytes decodificados  quando decode=True.
            list[]:      Lista vazia em caso de falha ou nenhum XML encontrado.

        Exemplo:
            # Baixar NFe de janeiro/2025 como base64 bruto
            xmls_b64 = client.baixar("2025-01-01", "2025-01-31", "NFe")

            # Baixar CTe já decodificado
            xmls_bytes = client.baixar("2025-01-01", "2025-01-31", "CTe", decode=True)

            # Paginação manual
            xmls_b64 = client.baixar("2025-01-01", "2025-01-31", "NFe", take=50, skip=0)
        """
        if not self.api_key or not self.email:
            print("api_key e email são obrigatórios")
            return []

        if isinstance(xml_type, str):
            if xml_type not in self.XML_TYPES:
                raise ValueError(
                    f"xml_type inválido: '{xml_type}'. "
                    f"Valores aceitos: {list(self.XML_TYPES.keys())} ou inteiros 1–5."
                )
            xml_type_int = self.XML_TYPES[xml_type]
        else:
            xml_type_int = int(xml_type)

        # NFSe usa apenas data (sem hora)
        if xml_type_int == self.XML_TYPES["NFSe"]:
            date_start_fmt = self._fmt_date(date_start)[:10]
            date_end_fmt = self._fmt_date(date_end, end_of_day=True)[:10]
        else:
            date_start_fmt = self._fmt_date(date_start)
            date_end_fmt = self._fmt_date(date_end, end_of_day=True)

        body = {
            "DataEmissaoInicio": date_start_fmt,
            "DataEmissaoFim": date_end_fmt,
            "XmlType": xml_type_int,
        }

        if downloadevent:
            body["Downloadevent"] = True
        if take is not None:
            body["Take"] = take
        if skip is not None:
            body["Skip"] = skip

        body.update(kwargs)

        response = self.request("BaixarXmlsV2", body)

        if response is None:
            return []

        if response.status_code == 404:
            return []

        if response.status_code == 504:
            if self.print_error:
                print("Gateway Time-out: muitos XMLs para o período solicitado. Use paginação (take/skip).")
            return []

        if response.status_code != 200:
            return []

        body_json = response.json()
        if isinstance(body_json, dict):
            raw_list = body_json.get("xmls", [])
        else:
            raw_list = body_json

        if not raw_list:
            return []

        if decode:
            return [base64.b64decode(item) for item in raw_list if item is not None]

        return [item for item in raw_list if item is not None]
