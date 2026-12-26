"""Texts the server writes: English in the code, Portuguese with "lang": "pt" in config.json."""
LINGUA = "en"
PT = {
    "permission: {0}": "permissão: {0}", "plan to approve": "plano para aprovar", "question for you": "pergunta para você",
    "waiting for you": "esperando você", "background task": "tarefa em segundo plano", "interrupted": "interrompido",
    "today": "hoje", "tomorrow": "amanhã", "late · {0}": "atrasado · {0}", "by {0}": "até {0}",
    "Mon": "seg", "Tue": "ter", "Wed": "qua", "Thu": "qui", "Fri": "sex", "Sat": "sáb", "Sun": "dom",
    "{0} calendar did not answer": "Agenda {0} não respondeu",
    "{0} did not answer": "{0} não respondeu",
    "Connect the phone": "Conectar o celular",
    "Phone on the same Wi-Fi. Point the camera:": "Celular na mesma Wi-Fi. Aponte a câmera:",
    "This address gives access to the panel: do not share it.": "Este endereço dá acesso ao painel: não compartilhe.",
    "Open /connect on the computer and scan the QR code.": "Abra /connect no notebook e leia o QR code.",
}


def tr(texto, *valores):
    return (PT.get(texto, texto) if LINGUA == "pt" else texto).format(*valores)
