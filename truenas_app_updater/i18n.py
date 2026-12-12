"""UI texts in English and Brazilian Portuguese."""

LANGS = ("en", "pt-BR")
LANG_NAMES = {"en": "English", "pt-BR": "Português"}

_TEXTS = {
    "en": {
        # layout
        "nav.label": "Main menu",
        "nav.status": "Status",
        "nav.connection": "Connection",
        "nav.apps": "Apps",
        "nav.schedule": "Schedule",
        "nav.safety": "Safety",
        "nav.history": "History",
        "lang.label": "Language",
        "demo.banner": "Demo mode: the NAS and its apps are simulated. Nothing real is updated.",
        "saved": "Saved.",
        "error.400": "Bad request",
        "error.400.text": "The browser sent something this page does not understand.",
        "error.403": "Not allowed",
        "error.403.text": "This form was not sent by a page of truenas-app-updater.",
        "error.404": "Page not found",
        "error.404.text": "There is no page at this address.",
        "error.back": "Back to Status",
        "btn.check": "Check now",
        "btn.update": "Update now",
        "btn.test": "Test",
        "btn.save": "Save",

        # status
        "status.no_connection": "The connection to TrueNAS has not been set up yet.",
        "status.go_connection": "Set up the connection",
        "status.auth_error": "TrueNAS refused the user name or the API key. Check them on the "
                             "Connection page.",
        "status.error": "TrueNAS could not be reached: {error}",
        "status.was_busy": "Something else was running. Try again when it has finished.",
        "status.checking": "Looking for updates…",
        "status.preparing": "Starting the run…",
        "status.updating": "Updating {app}… The page updates by itself.",
        "status.all_current": "All {count} apps are up to date.",
        "status.updates": "Apps with an update: {count}. They are applied in the next run.",
        "status.waiting": "Apps with an update: {count}. Waiting for you: {waiting}.",
        "status.checked": "Checked at {time}",
        "status.never_checked": "Not checked yet",
        "status.schedule_off": "No run is scheduled",
        "status.next_run": "Next run: {day} at {time}, until {end}",
        "status.self": "this updater",
        "status.current": "Up to date",
        "status.changelog": "What changes",
        "col.app": "App",
        "col.state": "State",
        "col.installed": "Installed",
        "col.update": "Update",
        "col.policy": "What to do with updates",
        "kind.image": "Newer image, same version",
        "kind.catalog": "catalog",
        "kind.minor": "minor",
        "kind.major": "MAJOR",
        "fate.auto": "Applied in the next run.",
        "fate.notify": "Waits for you: this app is never updated by itself.",
        "fate.major": "Waits for you: this app's new major versions are not applied by "
                      "themselves.",
        "fate.ignored": "Ignored.",
        "fate.stopped": "Left alone: the app is stopped.",

        # connection
        "connection.intro": "How truenas-app-updater reaches your TrueNAS. It uses the same "
                            "API as the TrueNAS pages; Docker is never touched.",
        "field.url": "TrueNAS address",
        "help.url": "For example https://192.168.1.10. It must start with https://, because "
                    "TrueNAS revokes an API key that is sent without encryption.",
        "field.username": "User name",
        "help.username": "The TrueNAS user that owns the API key.",
        "field.api_key": "API key",
        "help.api_key": "Created in TrueNAS under Credentials, Users, API Keys. It is stored "
                        "on this host and never shown again.",
        "help.api_key.kept": "A key is stored. Leave this empty to keep it, or type another "
                             "one to replace it.",
        "field.verify_tls": "Verify the TrueNAS certificate",
        "help.verify_tls": "Leave it off for the self-signed certificate that TrueNAS creates "
                           "by itself.",
        "connection.result": "Test result",
        "connection.ok": "Signed in. TrueNAS lists {count} apps.",
        "connection.fail.auth": "TrueNAS refused the user name or the API key.",
        "connection.fail.error": "No answer from TrueNAS: {error}",
        "connection.need_test": "Save is unlocked by a passed test of exactly these values.",
        "err.retest": "Something was changed after the test. Test again, then save.",
        "err.url": "Type an address that starts with https://",
        "err.required": "This cannot be empty.",
        "err.choice": "Choose one of the options.",

        # apps
        "apps.intro": "What a scheduled run does when an app has an update. The \"Update now\" "
                      "button of the Status page always works, whatever is chosen here.",
        "field.default_policy": "Apps installed later",
        "help.default_policy": "What an app gets until you choose for it in the list above.",
        "field.only_running": "Leave stopped apps alone",
        "help.only_running": "An app that is not running when the run starts is not updated.",
        "apps.none": "The apps appear here once the connection to TrueNAS works.",
        "policy.always": "Always update by itself, new major versions included",
        "policy.auto": "Update by itself, except to a new major version",
        "policy.notify": "Never update by itself; wait for me",
        "policy.ignore": "Ignore",

        # schedule
        "schedule.intro": "When the updates are applied.",
        "field.enabled": "Run on a schedule",
        "field.days": "Days",
        "field.start": "Start at",
        "help.start": "The run starts at this time on the chosen days.",
        "field.end": "No update starts after",
        "help.end": "An update that is already running is finished; the remaining apps wait "
                    "for the next run.",
        "field.timezone": "Time zone",
        "help.timezone": "Used for the schedule and for every time shown in these pages.",
        "schedule.rules": "A run that could not start on time, because this app or the NAS "
                          "was off, is not made up for later. Nothing is updated when this app "
                          "starts.",
        "day.0": "Monday",
        "day.1": "Tuesday",
        "day.2": "Wednesday",
        "day.3": "Thursday",
        "day.4": "Friday",
        "day.5": "Saturday",
        "day.6": "Sunday",
        "err.time": "Type a time, such as 03:00.",
        "err.days": "Choose at least one day.",
        "err.timezone": "Choose a time zone from the list.",

        # safety
        "safety.intro": "TrueNAS always takes a snapshot of the storage it manages for an app "
                        "(ix-volumes) before updating it. These settings add to that.",
        "field.snapshot_hostpaths": "Also take a snapshot of the app's host paths",
        "help.snapshot_hostpaths": "Datasets that you mounted into the app are included in "
                                   "the snapshot. Paths that are not datasets are skipped by "
                                   "TrueNAS.",
        "field.auto_rollback": "Roll back an app that does not start after its update",
        "help.auto_rollback": "The app goes back to the version it had, with its snapshot. "
                              "Data written by the new version is lost. Not used when only "
                              "the image changed.",
        "field.start_timeout": "Wait for the app to be running, in seconds",
        "help.start_timeout": "After this the update counts as failed. From 60 to 3600.",
        "err.timeout": "Type a number from 60 to 3600.",

        # history
        "history.empty": "Nothing has run yet.",
        "history.nothing": "No app had an update.",
        "history.error": "The run could not talk to TrueNAS: {error}",
        "history.not_configured": "The connection to TrueNAS is not set up.",
        "history.took": "took {duration}",
        "history.unfinished": "not finished",
        "history.running": "running now",
        "schedule.off": "The schedule is off: nothing is updated by itself.",
        "trigger.schedule": "Scheduled run",
        "trigger.manual": "\"Update now\" button",
        "outcome.updated": "UPDATED",
        "outcome.redeployed": "UPDATED",
        "outcome.pending": "WAITING",
        "outcome.skipped": "SKIPPED",
        "outcome.failed": "FAILED",
        "outcome.rolled_back": "ROLLED BACK",
        "outcome.restarting": "RESTARTED",
        "reason.ignored": "The app is set to be ignored.",
        "reason.stopped": "The app was stopped.",
        "reason.window": "The time for starting updates was over.",
        "reason.major": "New major version: it waits for the \"Update now\" button.",
        "reason.notify": "This app is never updated by itself.",
        "reason.error": "TrueNAS answered: {text}",
        "reason.not_running": "The app did not come back up. Its state: {text}.",
        "reason.no_rollback": "The app did not come back up (state: {text}) and TrueNAS has no "
                              "previous version to roll back to.",
        "reason.rollback_failed": "The app did not come back up, and the rollback failed: "
                                  "{text}",
    },
    "pt-BR": {
        "nav.label": "Menu principal",
        "nav.status": "Status",
        "nav.connection": "Conexão",
        "nav.apps": "Apps",
        "nav.schedule": "Agenda",
        "nav.safety": "Segurança",
        "nav.history": "Histórico",
        "lang.label": "Idioma",
        "demo.banner": "Modo de demonstração: o NAS e os apps são simulados. Nada real é "
                       "atualizado.",
        "saved": "Salvo.",
        "error.400": "Pedido inválido",
        "error.400.text": "O navegador enviou algo que esta página não entende.",
        "error.403": "Não permitido",
        "error.403.text": "Este formulário não foi enviado por uma página do "
                          "truenas-app-updater.",
        "error.404": "Página não encontrada",
        "error.404.text": "Não existe página neste endereço.",
        "error.back": "Voltar ao Status",
        "btn.check": "Verificar agora",
        "btn.update": "Atualizar agora",
        "btn.test": "Testar",
        "btn.save": "Salvar",

        "status.no_connection": "A conexão com o TrueNAS ainda não foi configurada.",
        "status.go_connection": "Configurar a conexão",
        "status.auth_error": "O TrueNAS recusou o usuário ou a chave de API. Confira os dois "
                             "na página Conexão.",
        "status.error": "Não foi possível falar com o TrueNAS: {error}",
        "status.was_busy": "Outra tarefa estava em andamento. Tente de novo quando ela "
                           "terminar.",
        "status.checking": "Procurando atualizações…",
        "status.preparing": "Iniciando a execução…",
        "status.updating": "Atualizando {app}… A página se atualiza sozinha.",
        "status.all_current": "Os {count} apps estão atualizados.",
        "status.updates": "Apps com atualização: {count}. Elas são aplicadas na próxima "
                          "execução.",
        "status.waiting": "Apps com atualização: {count}. Esperando por você: {waiting}.",
        "status.checked": "Verificado às {time}",
        "status.never_checked": "Ainda não verificado",
        "status.schedule_off": "Nenhuma execução agendada",
        "status.next_run": "Próxima execução: {day} às {time}, até {end}",
        "status.self": "este atualizador",
        "status.current": "Atualizado",
        "status.changelog": "O que muda",
        "col.app": "App",
        "col.state": "Estado",
        "col.installed": "Instalado",
        "col.update": "Atualização",
        "col.policy": "O que fazer com as atualizações",
        "kind.image": "Imagem mais nova, mesma versão",
        "kind.catalog": "catálogo",
        "kind.minor": "menor",
        "kind.major": "MAJOR",
        "fate.auto": "Aplicada na próxima execução.",
        "fate.notify": "Espera por você: este app nunca é atualizado sozinho.",
        "fate.major": "Espera por você: versão major nova deste app não é aplicada "
                      "sozinha.",
        "fate.ignored": "Ignorada.",
        "fate.stopped": "Não será aplicada: o app está parado.",

        "connection.intro": "Como o truenas-app-updater chega ao seu TrueNAS. Ele usa a mesma "
                            "API das páginas do TrueNAS; o Docker nunca é tocado.",
        "field.url": "Endereço do TrueNAS",
        "help.url": "Por exemplo https://192.168.1.10. Precisa começar com https://, porque o "
                    "TrueNAS revoga a chave de API enviada sem criptografia.",
        "field.username": "Usuário",
        "help.username": "O usuário do TrueNAS que é dono da chave de API.",
        "field.api_key": "Chave de API",
        "help.api_key": "Criada no TrueNAS em Credentials, Users, API Keys. Fica guardada "
                        "neste host e nunca mais é mostrada.",
        "help.api_key.kept": "Há uma chave guardada. Deixe vazio para mantê-la ou digite "
                             "outra para trocá-la.",
        "field.verify_tls": "Verificar o certificado do TrueNAS",
        "help.verify_tls": "Deixe desligado para o certificado autoassinado que o TrueNAS "
                           "cria sozinho.",
        "connection.result": "Resultado do teste",
        "connection.ok": "Login feito. O TrueNAS lista {count} apps.",
        "connection.fail.auth": "O TrueNAS recusou o usuário ou a chave de API.",
        "connection.fail.error": "Sem resposta do TrueNAS: {error}",
        "connection.need_test": "O botão Salvar é liberado por um teste aprovado exatamente "
                                "com estes valores.",
        "err.retest": "Algo foi alterado depois do teste. Teste de novo e depois salve.",
        "err.url": "Digite um endereço que comece com https://",
        "err.required": "Não pode ficar vazio.",
        "err.choice": "Escolha uma das opções.",

        "apps.intro": "O que a execução agendada faz quando um app tem atualização. O botão "
                      "\"Atualizar agora\" da página Status funciona sempre, seja qual for a "
                      "escolha feita aqui.",
        "field.default_policy": "Apps instalados depois",
        "help.default_policy": "O que um app novo recebe até você escolher por ele na lista "
                               "acima.",
        "field.only_running": "Não mexer em apps parados",
        "help.only_running": "Um app que não está em execução quando a execução começa não é "
                             "atualizado.",
        "apps.none": "Os apps aparecem aqui quando a conexão com o TrueNAS funcionar.",
        "policy.always": "Atualizar sempre sozinho, inclusive para versão major nova",
        "policy.auto": "Atualizar sozinho, menos para uma versão major nova",
        "policy.notify": "Nunca atualizar sozinho; esperar por mim",
        "policy.ignore": "Ignorar",

        "schedule.intro": "Quando as atualizações são aplicadas.",
        "field.enabled": "Executar na agenda",
        "field.days": "Dias",
        "field.start": "Começar às",
        "help.start": "A execução começa nesta hora, nos dias escolhidos.",
        "field.end": "Nenhuma atualização começa depois das",
        "help.end": "A atualização que já estiver em andamento termina; os apps restantes "
                    "ficam para a próxima execução.",
        "field.timezone": "Fuso horário",
        "help.timezone": "Usado na agenda e em todas as horas mostradas nestas páginas.",
        "schedule.rules": "A execução que não pôde começar na hora, porque este app ou o NAS "
                          "estava desligado, não é recuperada depois. Nada é atualizado quando "
                          "este app inicia.",
        "day.0": "segunda-feira",
        "day.1": "terça-feira",
        "day.2": "quarta-feira",
        "day.3": "quinta-feira",
        "day.4": "sexta-feira",
        "day.5": "sábado",
        "day.6": "domingo",
        "err.time": "Digite uma hora, como 03:00.",
        "err.days": "Escolha pelo menos um dia.",
        "err.timezone": "Escolha um fuso horário da lista.",

        "safety.intro": "O TrueNAS sempre tira um snapshot do armazenamento que ele gerencia "
                        "para o app (ix-volumes) antes de atualizá-lo. Estas opções se somam "
                        "a isso.",
        "field.snapshot_hostpaths": "Tirar snapshot também dos host paths do app",
        "help.snapshot_hostpaths": "Os datasets que você montou no app entram no snapshot. "
                                   "Caminhos que não são datasets são pulados pelo TrueNAS.",
        "field.auto_rollback": "Reverter o app que não iniciar depois da atualização",
        "help.auto_rollback": "O app volta para a versão que tinha, com o snapshot. Os dados "
                              "gravados pela versão nova são perdidos. Não se aplica quando só "
                              "a imagem mudou.",
        "field.start_timeout": "Esperar o app entrar em execução, em segundos",
        "help.start_timeout": "Depois disso a atualização conta como falha. De 60 a 3600.",
        "err.timeout": "Digite um número de 60 a 3600.",

        "history.empty": "Nada foi executado ainda.",
        "history.nothing": "Nenhum app tinha atualização.",
        "history.error": "A execução não conseguiu falar com o TrueNAS: {error}",
        "history.not_configured": "A conexão com o TrueNAS não está configurada.",
        "history.took": "durou {duration}",
        "history.unfinished": "não terminou",
        "history.running": "em andamento",
        "schedule.off": "A agenda está desligada: nada é atualizado sozinho.",
        "trigger.schedule": "Execução agendada",
        "trigger.manual": "Botão \"Atualizar agora\"",
        "outcome.updated": "ATUALIZADO",
        "outcome.redeployed": "ATUALIZADO",
        "outcome.pending": "ESPERANDO",
        "outcome.skipped": "PULADO",
        "outcome.failed": "FALHOU",
        "outcome.rolled_back": "REVERTIDO",
        "outcome.restarting": "REINICIADO",
        "reason.ignored": "O app está marcado para ser ignorado.",
        "reason.stopped": "O app estava parado.",
        "reason.window": "A hora limite para começar atualizações já tinha passado.",
        "reason.major": "Versão major nova: espera pelo botão \"Atualizar agora\".",
        "reason.notify": "Este app nunca é atualizado sozinho.",
        "reason.error": "O TrueNAS respondeu: {text}",
        "reason.not_running": "O app não voltou a funcionar. Estado: {text}.",
        "reason.no_rollback": "O app não voltou a funcionar (estado: {text}) e o TrueNAS não "
                              "tem versão anterior para reverter.",
        "reason.rollback_failed": "O app não voltou a funcionar e a reversão falhou: {text}",
    },
}


def t(lang: str, key: str, **values) -> str:
    text = _TEXTS.get(lang, _TEXTS["en"]).get(key)
    if text is None:
        text = _TEXTS["en"][key]
    return text.format(**values) if values else text


def pick(cookie_value: str | None, accept_language: str | None) -> str:
    """Language for a request: the cookie if valid, else the browser's preference, else English."""
    if cookie_value in LANGS:
        return cookie_value
    for part in (accept_language or "").split(","):
        tag = part.split(";")[0].strip().lower()
        if tag.startswith("pt"):
            return "pt-BR"
        if tag.startswith("en"):
            return "en"
    return "en"


def duration(seconds: float) -> str:
    """Compact duration, the same in both languages: 25 s, 34 min 25 s, 2 h 05 min, 3 d 2 h."""
    s = max(0, int(seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    if s < 86400:
        return f"{s // 3600} h {s % 3600 // 60:02d} min"
    return f"{s // 86400} d {s % 86400 // 3600} h"
