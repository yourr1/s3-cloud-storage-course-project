# Полный алгоритм выполнения работы: вариант №16

Дата подготовки: **7 ноября 2026 года**. Документ рассчитан на Windows-компьютер
студента и Ubuntu Server 24.04 в учебном OpenStack.

**Тема:** «Сравнение публичного и частного S3-совместимого объектного хранилища».

**Итог работы:** развернуть SeaweedFS на ВМ OpenStack, подготовить приватный бакет
Yandex Object Storage, проверить оба одним Python-клиентом, измерить задержки и
скорость, оформить отчёт, презентацию и комплект воспроизведения.

## 1. Что именно мы делаем и зачем

Проблема: приложению нужно хранить файлы, а владелец выбирает между управляемым
хранилищем провайдера и собственным сервисом. Требуется проверить переносимость
базового сценария и понять различия в доступе, эксплуатации, производительности
и расходах. Проверяемая гипотеза: базовые операции можно выполнить тем же кодом,
изменив endpoint, бакет, регион и ключи.

Объектное хранилище хранит **объекты** внутри **бакетов**. S3 API — набор запросов
для записи, чтения, списка и удаления. Совместимость с частью S3 API не означает
совпадение всех возможностей Amazon S3.

Будет два практических стенда:

| Часть | Что это | Где находится |
|---|---|---|
| Клиент эксперимента | Python-программа `s3lab` | Твой Windows-компьютер |
| Частный сервис | SeaweedFS в Docker на Ubuntu | ВМ учебного OpenStack |
| Публичный сервис | Управляемое Yandex Object Storage | Yandex Cloud |
| Локальный пилот, по желанию | SeaweedFS в Docker Desktop | Твой компьютер, отдельный от облачных замеров |

Схема доступа:

```text
Windows: Python-клиент
    ├─ VPN → SSH-туннель, локальный порт 8334
    │           → Ubuntu OpenStack, 127.0.0.1:8333 → SeaweedFS
    └─ HTTPS → storage.yandexcloud.net → приватный бакет Yandex
```

SeaweedFS развёртывается поверх IaaS OpenStack. В этой схеме мы не настраиваем
встроенное объектное хранилище OpenStack Swift или Ceph RGW: они входят в обзор
альтернатив. Одноузловой стенд также не демонстрирует отказоустойчивый кластер.

Предоставленные `student.ovpn` и учётная запись относятся к учебному OpenStack.
Доступ в Yandex Cloud оформляется отдельно. В выбранной архитектуре отдельный
bare metal не используется; если преподаватель требует его обязательную практику,
это будет дополнительным условием, а не результатом этой схемы.

## 2. Как читать команды и что уже подготовлено

**PowerShell** — терминал на твоём Windows-компьютере. **Ubuntu/Bash** — терминал
после подключения по SSH к ВМ. **Браузер** — действия в панели нужного облака.
Не вставляй команды PowerShell в Ubuntu и наоборот.

Все обозначения `REPLACE_WITH_...` нужно заменить своими значениями. Имена сети,
образа, проекта и flavor учебного облака пока не установлены: в инструкции их
невозможно честно подставить заранее.

| Файл или папка | Назначение и текущее состояние |
|---|---|
| `src/s3lab/` | Подготовленный клиент проверки и измерений |
| `pyproject.toml` | Зависимости и установка клиента |
| `compose.yaml` | SeaweedFS 4.48 с закреплённым digest образа |
| `scripts/init_env.py` | Генерация локальных случайных ключей для собственного стенда |
| `.env.example` | Пример параметров SeaweedFS, не готовые секреты |
| `.env.yandex.example` | Шаблон параметров публичного сервиса |
| `infra/openstack/` | Альтернативное создание ВМ через Terraform |
| `docs/experiment-protocol.md` | Определение измерений и их ограничений |
| `results/` | Появится после реальных запусков |

На дату подготовки проверены справка Python CLI и `docker compose ... config --quiet`.
Реальные проверки S3, ВМ OpenStack, доступ к бакету Yandex и измерения пока не
подтверждены. Автоматических тестов в текущем дереве проекта нет. Инструкция
ниже — порядок выполнения, а не заявление о завершённой практической работе.

## 3. Подготовить компьютер и рабочую папку

**Где:** Windows, PowerShell.

Открой PowerShell и перейди в существующую папку проекта:

```powershell
Set-Location -LiteralPath 'C:\Users\rinat\OneDrive\Документы\ChatGPT\облачные вычисления'
python --version
ssh -V
```

Нужен Python 3.11 или новее и OpenSSH client. Python в этом проекте ранее был
установлен; если команда не находится, установи Python с официального сайта
или исправь PATH. Для `ssh` в Windows можно установить компонент OpenSSH Client.

Если `.venv` ещё нет, выполни один раз:

```powershell
python -m venv .venv
```

Затем установи клиент и проверь команды:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m s3lab --help
.\.venv\Scripts\python.exe -m s3lab check --help
.\.venv\Scripts\python.exe -m s3lab benchmark --help
```

Активировать окружение через `Activate.ps1` не обязательно: прямой путь к Python
обходит возможные ограничения ExecutionPolicy. В справке должны быть подкоманды
`check` и `benchmark`. Флаг `--env-file` пишется **после** подкоманды.

Создай папки результатов:

```powershell
New-Item -ItemType Directory -Force -Path results\openstack, results\yandex, results\local, results\evidence | Out-Null
$labSecretsDir = Join-Path $env:LOCALAPPDATA 's3-cloud-lab-secrets'
New-Item -ItemType Directory -Force -Path $labSecretsDir | Out-Null
```

Рабочий проект расположен в OneDrive. Заполненные `.env` храним отдельно в
`$labSecretsDir`, вне этой папки: `.gitignore` не отключает синхронизацию OneDrive.
В этом же первом окне PowerShell переменная понадобится для последующих команд.

**Критерий успеха:** все три команды справки выполняются без ошибок импорта.
Это проверяет установку клиента, но ещё не доступ к хранилищу.

## 4. Подключить учебный VPN и войти в OpenStack

**Где:** OpenVPN Connect и браузер на Windows.

1. Открой OpenVPN Connect.
2. Если профиля ещё нет, выбери импорт из файла и укажи последний присланный
   `C:\Users\rinat\Downloads\Telegram Desktop\student.ovpn`.
3. Если `student` уже импортирован, выбери его. Не создавай одновременно
   подключения обоими выданными профилями.
4. Нажми Connect. Дождись `Securely Connected!`.
5. Открой [панель учебного OpenStack](https://cloud.crplab.ru).
6. Используй выданный логин и последний пароль из сообщения преподавателя.
   Пароль от OpenStack не является статическим S3-ключом и не вставляется в `.env`.
7. Выбери нужный проект в переключателе панели. Если форма требует domain и его
   значение не указано, получи его из инструкции лаборатории; не перебирай варианты.

При прошлой проверке 29 октября у `cloud.crplab.ru` был просроченный сертификат
с окончанием действия 19 июля 2026 года. Его текущий статус здесь не проверялся.
Если браузер всё ещё показывает ошибку сертификата, нужен исправленный сертификат
или согласованный администратором адрес доступа. Не добавляй `insecure` и не
отключай проверку TLS в клиентских настройках ради входа.

**Критерий успеха:** открывается рабочая панель проекта. Подключение VPN само
по себе ещё не доказывает доступность ВМ или наличие прав на её создание.

## 5. Проверить ресурсы и выбрать параметры ВМ

**Где:** браузер, Horizon/OpenStack. Названия разделов могут немного отличаться
в зависимости от версии и языка панели.

1. **Project → Compute → Overview**: посмотри квоты instances, vCPU и RAM.
2. **Project → Network → Networks**: найди предоставленную учебную сеть.
3. В списке образов или мастере создания ВМ найди **Ubuntu Server 24.04 cloud image**.
4. Выбери доступный flavor. Ориентир учебного проекта: **2 vCPU, 4 GiB RAM,
   диск 20 GiB**. Это рекомендуемая конфигурация, а не подтверждённая квота лаборатории.
5. Выясни, как осуществляется SSH: прямо к fixed IP через VPN, через floating IP
   или через предоставленный bastion. Доступность панели не гарантирует маршрут
   к tenant-сети.
6. Для общей учётной записи используй уникальные имена, например
   `s3lab-rinat-01`, `s3lab-rinat-key`, `s3lab-rinat-sg`.

Сохрани без секретов: имя/ID проекта, сеть, образ, flavor, параметры диска и способ
доступа. Работай только со своими ресурсами; существующие общие настройки не меняй.

## 6. Создать SSH-ключ и ограниченную группу доступа

**Где:** сначала Windows PowerShell, затем браузер OpenStack.

Задай путь для отдельного ключа лабораторной:

```powershell
$labSshKey = Join-Path $env:USERPROFILE '.ssh\s3lab_ed25519'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $labSshKey) | Out-Null
Test-Path -LiteralPath $labSshKey
```

Если вывод `False`, создай пару ключей. Если `True`, сначала выясни, чей это ключ;
существующий файл не перезаписывай.

```powershell
ssh-keygen -t ed25519 -f "$labSshKey" -C 's3-cloud-lab'
Get-Content -LiteralPath "$labSshKey.pub"
```

`ssh-keygen` предложит passphrase. Запомни его, если задаёшь: это локальная защита
SSH-ключа. В OpenStack импортируется только текст файла с расширением `.pub`.

В панели:

1. **Project → Compute → Key Pairs → Import Key Pair**.
2. Имя `s3lab-rinat-key`; тип SSH Key, если поле есть.
3. Вставь публичный ключ и импортируй.
4. **Project → Network → Security Groups → Create Security Group**.
5. Создай `s3lab-rinat-sg`.
6. **Manage Rules → Add Rule → SSH**, TCP/22, источник — разрешённый адрес или
   подсеть VPN клиента в CIDR, например фактический адрес с `/32`.

Источник для security group должен соответствовать тому, что видит облако.
Адрес с сайта «мой IP» может не совпадать из-за VPN/NAT. Если правильный CIDR
не указан, его сообщает администратор лаборатории. Не подставляй примерный IP
и не открывай SSH для `0.0.0.0/0` в качестве исправления маршрута.

Входящий TCP/8333 не нужен: доступ к S3 пойдёт внутри SSH-туннеля.
Исходящий доступ ВМ к DNS и HTTPS необходим для apt и загрузки образа.

Официальное описание: [Horizon — настройка ключей и доступа](https://docs.openstack.org/horizon/latest/user/configure-access-and-security-for-instances.html).

## 7. Создать ВМ и получить её адрес

**Где:** браузер OpenStack.

Открой **Project → Compute → Instances → Launch Instance**:

| Поле/вкладка | Что указать |
|---|---|
| Details | Уникальное имя, количество 1 |
| Source | Ubuntu Server 24.04 cloud image |
| Flavor | Выбранные vCPU/RAM/диск |
| Networks | Предоставленная tenant-сеть |
| Security Groups | Созданная группа `s3lab-rinat-sg` |
| Key Pair | Публичный ключ `s3lab-rinat-key` |
| Configuration / Customization | Содержимое `infra/openstack/cloud-init.yaml`, если есть поле user-data |

Если мастер создаёт загрузочный volume, запиши его ID и значение «удалять volume
при удалении ВМ»: это влияет на последующую уборку ресурсов.

Нажми Launch Instance, дождись состояния **ACTIVE** и завершения первоначальной
настройки. При ошибке смотри **Log/Console** своей ВМ. Обычный Ubuntu cloud image
рассчитан на SSH-ключ; вход `ubuntu` через VNC с выданным паролем OpenStack
не является стандартным способом.

Скопируй fixed IP. На Windows задай его вместо заглушки:

```powershell
$labVmIp = 'REPLACE_WITH_ACTUAL_VM_IP'
Test-NetConnection $labVmIp -Port 22
```

Нужен `TcpTestSucceeded: True`. Если fixed IP не маршрутизируется через VPN,
проверь сеть и правила. Если лаборатория предоставляет floating IP:
**Project → Network → Floating IPs → Allocate IP To Project → выбрать пул →
Allocate → Associate → порт своей ВМ**. После этого используй floating IP как
`$labVmIp`. Если разрешён только bastion, следуй выданной схеме с `ssh -J`.
Не создавай новый router или сеть без понимания топологии лаборатории.

Если администратор указал bastion, все последующие соединения SSH, SCP и туннель
должны использовать его. Удобнее один раз настроить файл
`C:\Users\rinat\.ssh\config` в редакторе, добавив правило для фактического адреса ВМ:

```sshconfig
Host REPLACE_WITH_ACTUAL_VM_IP
    ProxyJump REPLACE_WITH_BASTION_USER@REPLACE_WITH_BASTION_HOST
```

Подставь выданные адрес и пользователя. Если bastion требует отдельный SSH-ключ,
добавь для него отдельную `Host`-секцию с `IdentityFile` по инструкции лаборатории.
SSH и SCP читают этот config автоматически, поэтому одинаковый путь через
bastion будет применяться и к копированию файлов, и к туннелю ниже. При прямом
доступе правило `ProxyJump` не добавляется.

Описание мастера и адресации: [Horizon — запуск инстансов](https://docs.openstack.org/horizon/latest/user/launch-instances.html).

## 8. Войти на Ubuntu и подготовить Docker

**Где:** PowerShell → SSH, после подключения команды Ubuntu/Bash.

```powershell
ssh -i "$labSshKey" "ubuntu@$labVmIp"
```

При первом входе сверь fingerprint сервера с доверенной информацией лаборатории,
если она предоставлена. Не отключай глобально проверку SSH host keys.

Теперь ты находишься на ВМ. Выполни в **Ubuntu/Bash**:

```bash
cat /etc/os-release
sudo cloud-init status --wait
sudo systemctl is-active docker
sudo docker --version
sudo docker compose version
```

Если cloud-init был передан и завершился успешно, Docker уже должен быть установлен.
Если нет, для подтверждённого Ubuntu 24.04 используй пакетный путь этого проекта:

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 python3 curl
sudo systemctl enable --now docker
sudo docker compose version
```

Если `docker-compose-v2` не найден, проверь наличие компонента `universe` в
репозиториях Ubuntu. Не смешивай эту установку с пакетами `docker-ce` из другого
репозитория. Альтернативная официальная установка Docker использует другой
согласованный комплект пакетов.

Источники: [пакет Ubuntu Noble docker-compose-v2](https://packages.ubuntu.com/noble/docker-compose-v2),
[официальные способы установки Docker на Ubuntu](https://docs.docker.com/engine/install/ubuntu/).

Создай рабочие каталоги на ВМ:

```bash
install -d -m 700 /home/ubuntu/s3-cloud-lab
install -d -m 700 /home/ubuntu/s3-cloud-lab/scripts
exit
```

`exit` возвращает в PowerShell твоего компьютера.

## 9. Развернуть SeaweedFS на ВМ

**Где:** сначала Windows PowerShell из корня проекта, затем Ubuntu/Bash.

Копируй только необходимые файлы:

```powershell
scp -i "$labSshKey" .\compose.yaml "ubuntu@${labVmIp}:/home/ubuntu/s3-cloud-lab/"
scp -i "$labSshKey" .\scripts\init_env.py "ubuntu@${labVmIp}:/home/ubuntu/s3-cloud-lab/scripts/"
ssh -i "$labSshKey" "ubuntu@$labVmIp"
```

На ВМ выполни:

```bash
cd /home/ubuntu/s3-cloud-lab
umask 077
python3 scripts/init_env.py
chmod 600 .env
sudo docker compose config --quiet
sudo docker compose pull
sudo docker compose up -d --wait --wait-timeout 180
sudo docker compose ps
```

Генератор создаёт случайные локальные ключи, совпадающие у сервера и клиента,
и бакет `s3lab`. Существующий `.env` он сохраняет. Поэтому не копируй заранее
`.env.example` в `.env`: иначе в нём останутся шаблонные значения.

Команда `config --quiet` проверяет конфигурацию, не печатая подставленные секреты.
Закреплённый образ — `chrislusf/seaweedfs:4.48` с digest из `compose.yaml`.
S3 публикуется только на `127.0.0.1:8333` ВМ. Служебные порты наружу не публикуются.

**Ожидается:** контейнер работает, healthcheck проходит. Его healthcheck проверяет
отказ в неподписанном запросе и не заменяет полноценный S3-тест.
Если запуск неуспешен, проверь приватно `sudo docker compose logs --tail 80 seaweedfs`,
свободное место и доступ к реестру образов. Не включай необработанные логи с
учётными данными в отчёт.

На ВМ зафиксируй параметры для отчёта:

```bash
lscpu
free -h
df -h /
labSeaweedImage=$(sudo docker compose images -q seaweedfs)
sudo docker image inspect --format '{{json .RepoDigests}}' "$labSeaweedImage"
exit
```

Named volume сохраняет данные при пересоздании контейнера. Потерю ВМ или её диска
он не компенсирует. Возможности `mini` закреплены в [исходнике SeaweedFS 4.48](https://github.com/seaweedfs/seaweedfs/blob/4.48/weed/command/mini.go).

## 10. Настроить доступ Windows-клиента к SeaweedFS

**Где:** Windows PowerShell. Нужны два окна терминала.

Скачай созданный на ВМ файл параметров под отдельным именем:

```powershell
scp -i "$labSshKey" "ubuntu@${labVmIp}:/home/ubuntu/s3-cloud-lab/.env" (Join-Path $labSecretsDir '.env.openstack')
notepad (Join-Path $labSecretsDir '.env.openstack')
```

В редакторе поменяй **только endpoint клиента** на:

```dotenv
S3_ENDPOINT_URL=http://127.0.0.1:8334
```

Сохрани остальные ключи и `S3_BUCKET=s3lab`. Файл содержит секреты и хранится
вне рабочей папки OneDrive. Серверный `.env` сохраняет порт 8333; клиентский
8334 — вход в туннель на Windows. В отчёт и сдаваемый архив этот файл не входит.

Открой **второе окно PowerShell**, заново задай переменные и запусти туннель:

```powershell
$labSshKey = Join-Path $env:USERPROFILE '.ssh\s3lab_ed25519'
$labVmIp = 'REPLACE_WITH_ACTUAL_VM_IP'
ssh -i "$labSshKey" -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:8334:127.0.0.1:8333 "ubuntu@$labVmIp"
```

Пустое окно без приглашения после входа — нормальное поведение туннеля.
Оставь его открытым. Основные команды клиента выполняются в **первом окне**.

В первом окне проверь:

```powershell
Test-NetConnection 127.0.0.1 -Port 8334
```

Нужен `TcpTestSucceeded: True`. Открытый порт означает только наличие слушателя;
доступ к S3 подтверждает следующий функциональный тест.

## 11. Выполнить функциональную проверку частного стенда

**Где:** первое окно PowerShell, корень проекта. VPN и SSH-туннель включены.

Наш клиент предпочитает процессные переменные `S3_*` выбранному `.env`.
Если раньше задавал их вручную, очисти только перечисленные переменные текущего
окна; остальные переменные системы это не меняет:

```powershell
Remove-Item Env:\S3_ENDPOINT_URL, Env:\S3_ACCESS_KEY_ID, Env:\S3_SECRET_ACCESS_KEY, Env:\S3_BUCKET, Env:\S3_REGION, Env:\S3_SESSION_TOKEN -ErrorAction SilentlyContinue
```

Не экспортируй содержимое `.env` в PowerShell: указывай нужный файл при каждом запуске.

```powershell
.\.venv\Scripts\python.exe -m s3lab check --env-file "$labSecretsDir\.env.openstack" --output results/openstack/check.json
$LASTEXITCODE
```

Код завершения должен быть **0**. Посмотри результат:

```powershell
$labCheck = Get-Content -Raw -LiteralPath results/openstack/check.json | ConvertFrom-Json
$labCheck.status
$labCheck.checks | Format-Table name, passed, http_status
$labCheck.cleanup
```

Успех: `status = ok`, все проверки `passed = True`, `cleanup.errors` пуст.
Код 1 означает провал эксперимента; код 2 — ошибку конфигурации или запуска.
При ошибке конфигурации JSON может не создаться.

Клиент проверяет доступ к бакету, PUT, HEAD объекта и длину, GET с SHA-256,
LIST собственного префикса, отказ анонимному GET (401/403), успешный signed GET
с SHA-256 и подтверждение отсутствия объекта после DELETE. Он создаёт объект
в случайном UUID-префиксе и удаляет только свой ключ.

Истечение подписанной ссылки через заданное время не проверяется: TTL только
задаётся. Multipart, versioning, IAM-матрица и HA также не входят в этот тест.
Для бакета, уже созданного сервером, `--create-bucket` не требуется.

## 12. Подготовить публичное хранилище Yandex

**Где:** [консоль Yandex Cloud](https://console.yandex.cloud/), браузер.

Если вуз выдал каталог, используй его. Иначе нужен собственный доступ и платёжный
аккаунт, позволяющий использовать Object Storage. Условия зависят от текущего
аккаунта и региона. Перед созданием ресурсов проверь бюджет и [начало работы](https://yandex.cloud/ru/docs/storage/quickstart).

1. Выбери облако и отдельный учебный каталог.
2. Открой **Object Storage → Создать бакет**.
3. Укажи уникальное имя, например `s3lab-rinat-2026-<случайный-суффикс>`.
   Используй строчные латинские буквы, цифры и дефисы.
4. Выбери класс **Стандартное / Standard** и небольшой максимальный размер,
   например 1 GiB. Это ограничение хранимого объёма, а не всего денежного счёта.
5. Во всех параметрах публичного доступа оставь **С авторизацией**: чтение объектов,
   получение списка и чтение настроек.
6. Создай бакет. Для этого учебного опыта оставь versioning и object lock выключенными.

При versioning обычный DELETE может сохранять предыдущие версии; object lock
может запрещать удаление. Это потребовало бы другой процедуры очистки.
См. [создание бакета](https://yandex.cloud/ru/docs/storage/operations/buckets/create),
[версионирование](https://yandex.cloud/ru/docs/storage/operations/buckets/versioning),
[object lock](https://yandex.cloud/ru/docs/storage/operations/buckets/configure-object-lock).

Далее настрой служебную учётную запись:

1. В каталоге **Identity and Access Management → Сервисные аккаунты → Создать**.
2. Создай отдельный аккаунт `s3lab-client`.
3. Открой свой бакет: **Безопасность → Права доступа → Назначить роли**.
4. Выбери `s3lab-client`, роль **storage.editor**, сохрани привязку к этому бакету.
   Общие роли администратора облака клиенту не нужны.
5. Вернись в сервисный аккаунт: **Создать новый ключ → Создать статический ключ доступа**.
6. Сохрани локально идентификатор и секрет. Нужен именно статический access key,
   не API-ключ и не ключ SSH. Секрет обычно показывается один раз.

Если нужной операции нет из-за прав, её выполняет администратор выданного каталога.
Настройку «запрет доступа со статическими ключами» для этого опыта не включай:
используемый способ доступа и presigned URL зависят от статического ключа.

Официальные инструкции: [сервисный аккаунт](https://yandex.cloud/ru/docs/iam/operations/sa/create),
[IAM на бакете](https://yandex.cloud/ru/docs/storage/operations/buckets/iam-access),
[статические ключи](https://yandex.cloud/ru/docs/iam/operations/authentication/manage-access-keys).

## 13. Подключить клиент к Yandex и проверить его

**Где:** Windows PowerShell, корень проекта.

```powershell
Copy-Item -LiteralPath .env.yandex.example -Destination (Join-Path $labSecretsDir '.env.yandex')
notepad (Join-Path $labSecretsDir '.env.yandex')
```

Копирование делается один раз, если `.env.yandex` ещё нет. Существующие заполненные
параметры не заменяй шаблоном. Впиши в редакторе:

```dotenv
S3_ENDPOINT_URL=https://storage.yandexcloud.net
S3_ACCESS_KEY_ID=REPLACE_WITH_STATIC_ACCESS_KEY_ID
S3_SECRET_ACCESS_KEY=REPLACE_WITH_STATIC_SECRET
S3_BUCKET=REPLACE_WITH_YOUR_BUCKET_NAME
S3_REGION=ru-central1
```

Endpoint и region соответствуют [документации Yandex для boto3](https://yandex.cloud/ru/docs/storage/tools/boto).
Клиент уже выбирает SigV4 и path-style. Профиль AWS в `~/.aws` ему не требуется.

Выполни ту же проверку существующего бакета:

```powershell
.\.venv\Scripts\python.exe -m s3lab check --env-file "$labSecretsDir\.env.yandex" --output results/yandex/check.json
$LASTEXITCODE
$labCheck = Get-Content -Raw -LiteralPath results/yandex/check.json | ConvertFrom-Json
$labCheck.status
$labCheck.checks | Format-Table name, passed, http_status
$labCheck.cleanup
```

Переходи к измерениям только после `status = ok` для обоих стендов.
Не делай бакет публичным ради исправления `AccessDenied`: проверь ключ, роль,
имя бакета и выбранный `.env`.

## 14. Выполнить прогрев и основные измерения

**Где:** тот же Windows-компьютер, тот же клиент. Зафиксируй состояние VPN,
наличие SSH-туннеля, тип сети и время. По возможности исключи параллельные
загрузки, смену Wi-Fi и фоновые тесты.

Сначала отдельный прогрев, который не включается в основную таблицу:

```powershell
.\.venv\Scripts\python.exe -m s3lab benchmark --env-file "$labSecretsDir\.env.openstack" --sizes-mib 1 8 --repeats 3 --output results/openstack/warmup.json --csv results/openstack/warmup.csv
if ($LASTEXITCODE -ne 0) { throw 'OpenStack warmup failed; inspect JSON before continuing.' }
.\.venv\Scripts\python.exe -m s3lab benchmark --env-file "$labSecretsDir\.env.yandex" --sizes-mib 1 8 --repeats 3 --output results/yandex/warmup.json --csv results/yandex/warmup.csv
if ($LASTEXITCODE -ne 0) { throw 'Yandex warmup failed; inspect JSON before continuing.' }
```

Затем три запуска с размерами **1, 8, 32 MiB** и **5 повторами**. В цикле порядок
стендов чередуется; все результаты сохраняются отдельно. Если такие имена файлов
уже существуют, сначала сохрани предыдущую серию в отдельную папку, чтобы её не затереть.

```powershell
foreach ($labRun in 1..3) {
    $labRunName = 'run-{0:00}' -f $labRun
    $labProviders = if ($labRun % 2 -eq 1) { @('openstack', 'yandex') } else { @('yandex', 'openstack') }
    foreach ($labProvider in $labProviders) {
        .\.venv\Scripts\python.exe -m s3lab benchmark --env-file (Join-Path $labSecretsDir ".env.$labProvider") --sizes-mib 1 8 32 --repeats 5 --output "results/$labProvider/$labRunName.json" --csv "results/$labProvider/$labRunName.csv"
        if ($LASTEXITCODE -ne 0) { throw "Failed: $labProvider $labRunName. Inspect the saved result." }
    }
}
```

Каждый запуск делает 15 PUT и 15 GET: по 5 объектов каждого размера.
Успешный запуск даёт **30 строк CSV** и **6 групп summary**. DELETE своих объектов
выполняется в конце запуска в `finally`, включая обработанную ошибку. Принудительное
завершение программы или потеря доступа может помешать очистке.

В одном основном запуске — **205 MiB записи и 205 MiB чтения**. Три запуска —
615 MiB в каждом направлении **на один стенд**, без прогрева, проверок,
повторных запросов и протокольных накладных расходов.

Код ограничивает размер одного объекта 1–64 MiB, повторы 1–20 и суммарную
запись 512 MiB за запуск. Выбранная нагрузка укладывается в эти ограничения.

Таймер PUT охватывает вызов SDK. Таймер GET — вызов SDK и чтение всего тела ответа.
Генерация данных, SHA-256 и очистка вне таймера. Время включает повторы SDK;
GET сразу после PUT, влияние кэша не контролируется. Скорость выражена в **MiB/s**.

## 15. Проверить результаты и составить таблицу

**Где:** PowerShell и редактор отчёта/таблиц.

Для отдельного запуска:

```powershell
$labResult = Get-Content -Raw -LiteralPath results/openstack/run-01.json | ConvertFrom-Json
$labResult.status
$labResult.rows.Count
$labResult.cleanup
$labResult.summary | Format-Table size_bytes, operation, samples, latency_ms_p50, latency_ms_p95, aggregate_mib_per_second
```

Проверь `status = ok`, 30 строк, по 5 samples в каждой из 6 групп, пустой список
ошибок очистки. Для GET должно быть `sha256_verified = true`; у PUT это поле
пустое, потому что проверяется скачанное тело. При провале сохраняй неудачный
результат, исправляй причину и запускай новую серию с новыми именами.

Собери сводку по всем основным запускам без дополнительных Python-библиотек:

```powershell
$labSummary = foreach ($labProvider in @('openstack', 'yandex')) {
    foreach ($labFile in Get-ChildItem -LiteralPath "results/$labProvider" -Filter 'run-*.json') {
        $labData = Get-Content -Raw -LiteralPath $labFile.FullName | ConvertFrom-Json
        if ($labData.status -ne 'ok') { throw "Unsuccessful result: $($labFile.Name)" }
        foreach ($labGroup in $labData.summary) {
            [pscustomobject]@{
                provider = $labProvider
                run = $labFile.BaseName
                size_mib = $labGroup.size_bytes / 1MB
                operation = $labGroup.operation
                samples = $labGroup.samples
                p50_ms = $labGroup.latency_ms_p50
                p95_ms = $labGroup.latency_ms_p95
                mib_per_second = $labGroup.aggregate_mib_per_second
            }
        }
    }
}
$labSummary | Export-Csv -LiteralPath results/comparison.csv -NoTypeInformation -Encoding UTF8
$labSummary | Format-Table
```

В PowerShell `1MB` равно 1 048 576 байт, поэтому здесь это перевод в MiB.
В таблице сохраняются значения **по каждому запуску**. Не называй среднее из
трёх p95 «общим p95»: для общего перцентиля нужно объединить исходные
наблюдения из CSV и пересчитать его.

В Excel/LibreOffice импортируй CSV как UTF-8 с разделителем запятая; числовые
поля с точкой при необходимости импортируй с подходящей локалью. Сделай два
графика: размер → p50 PUT/GET и размер → MiB/s PUT/GET. Обозначь число наблюдений
и разброс между запусками. P95 при пяти наблюдениях — описательная оценка,
не измерение SLA.

Не выводи «хранилище A быстрее B вообще»: сравнивается весь путь от данного
клиента, включая сеть, SSH-туннель у OpenStack и HTTPS у публичного сервиса.
Не выдавай локальные измерения за облачные и не заявляй проверку отказоустойчивости.

## 16. Собрать доказательства и исследование расходов

**Где:** панели облаков, терминалы и `results/evidence/`.

| Доказательство | Что сохранить |
|---|---|
| Постановка и обзор | Формулировка проблемы, вопросы, таблица решений с источниками |
| OpenStack | Своя ВМ ACTIVE, образ/flavor/диск, назначенная группа и SSH-правило |
| Развёртывание | `docker compose ps`, digest образа, команды установки |
| Yandex | Приватность бакета, Standard, привязка роли к сервисному аккаунту |
| Функциональные результаты | Оба `check.json`, таблицы `checks` и результат очистки |
| Измерения | По 3 JSON/CSV на каждый стенд, отдельные warmup, `comparison.csv` |
| Контекст | UTC-время, версии SDK/кода, ОС/CPU/RAM клиента, ВМ/диск, сеть/VPN/туннель |
| Расходы | Датированные тарифы и расчёт по выбранной конфигурации |

Не снимай экран с паролями, содержимым `.env`, private key, статическими секретами
и полными signed URL. В JSON клиент сохраняет endpoint и бакет; при публичной
публикации оцени, нужно ли скрыть инфраструктурные идентификаторы.

Модель публичных расходов: объём × время хранения + операции + исходящий трафик.
Модель собственного сервиса: ВМ + диски + сеть/IP + резервирование + администрирование.
Смотри [актуальную тарификацию Yandex Object Storage](https://yandex.cloud/ru/docs/storage/pricing)
перед опытом; фиксируй дату, валюту и налоги. Бесплатный учебный доступ OpenStack
не означает нулевую экономическую стоимость аналогичного сервиса.

Лимит бакета 1 GiB не ограничивает стоимость повторных запросов и трафика.
Уведомления бюджета также не следует считать гарантированным автоматическим
отключением расходов. Объём эксперимента здесь ограничен самим сценарием.

## 17. Написать отчёт

**Где:** Word, Google Docs или другой редактор, разрешённый преподавателем.
Если объём/шаблон не заданы, используй структуру ниже без искусственного увеличения текста.

1. **Титульный лист:** вуз, дисциплина, тема, автор, группа, преподаватель, год.
2. **Проблема и цель:** зачем выбирать между managed и self-hosted, требования
   приложения, исследовательские вопросы и границы работы.
3. **Публичные облака:** AWS S3 и Yandex Object Storage; API, доступ, классы
   хранения, эксплуатация и модель цены. Практика выполняется в Yandex.
4. **Открытые и проприетарные сторонние решения:** SeaweedFS, Ceph RGW,
   OpenStack Swift+s3api и, например, коммерческий Cloudian HyperStore.
   Указывай реальные лицензии и ссылки; отделяй заявления вендора от проверенного.
5. **Обоснование выбора и архитектура:** схема, конфигурация ВМ/сети, single-node,
   закрытый S3 через SSH, сохранение данных в volume.
6. **Развёртывание в OpenStack:** фактические поля, созданные ресурсы, команды,
   успешные проверки и скриншоты.
7. **Публичная практика:** настройки бакета, сервисный аккаунт, права и результаты
   того же клиента на Yandex.
8. **Методика:** размеры, повторы, прогрев, таймеры, SHA-256, очистка, кэш/сеть,
   число наблюдений и формулы метрик.
9. **Фактические результаты:** совместимость по операциям, таблицы, графики,
   ошибки, ограничения и расходы. Значения берутся из сохранённых результатов.
10. **Выводы:** какие вопросы удалось проверить, где ограничения, когда подходит
    управляемый сервис и какие обязанности у собственного.
11. **Воспроизведение:** необходимые входные параметры, версии, команды и состав кода.
12. **Источники и приложения:** первичные ссылки с датами, дополнительные таблицы
    и выдержки безопасных конфигураций.

Основные источники для обзора: [AWS S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html),
[Yandex Object Storage](https://yandex.cloud/ru/docs/storage/),
[SeaweedFS](https://github.com/seaweedfs/seaweedfs),
[Ceph RGW S3 API, ветка Squid](https://docs.ceph.com/en/squid/radosgw/s3/),
[Swift middleware](https://docs.openstack.org/swift/latest/middleware.html),
[Cloudian HyperStore](https://cloudian.com/products/hyperstore/).
У Swift `latest` может быть dev-документацией: записывай версию, к которой относится тезис.

Не оставляй в финальном отчёте формулировки «будет измерено» вместо результатов.
Если этап недоступен, честно укажи ограничение и согласуй изменённый объём работы
с преподавателем. Теоретическое сравнение не заменяет требуемую публичную практику.

## 18. Сделать презентацию и подготовить выступление

**Где:** PowerPoint/Google Slides или другой разрешённый редактор.

Для теоретической проработки подходят 8–10 слайдов; после практики добавь результаты:

1. Тема, автор и цель.
2. Проблема хранения файлов и критерии выбора.
3. Объекты/бакеты/S3 API; что означает совместимость.
4. Публичные сервисы и открытые/проприетарные альтернативы.
5. Почему выбрана пара SeaweedFS + Yandex.
6. Архитектура OpenStack, VPN, SSH-туннель, приватный бакет.
7. Методика функциональных и скоростных проверок.
8. Подтверждённые результаты: одна таблица и один читаемый график.
9. Расходы, ограничения, single-node и влияние сети.
10. Выводы и ссылка/QR на очищенный комплект воспроизведения, если он опубликован.

Не публикуй QR или ссылку на репозиторий, пока комплект не проверен на секреты.
Для ранней теоретической защиты на слайде результатов явно напиши «план
эксперимента»; фактические цифры появятся после измерений.

Сценарий демонстрации: показать свою ВМ и контейнер → выполнить короткий `check`
для двух стендов → показать сохранённые измерения → объяснить выводы и ограничения.
Скоростные опыты полностью можно не повторять во время выступления, если формат
защиты допускает сохранённые данные. Длительность выступления возьми из требований
преподавателя и отрепетируй под неё.

Подготовь ответы: зачем S3, почему не полный Ceph, что делает OpenStack,
почему бакет закрыт, что доказывает SHA-256, как работают signed URL,
почему результаты зависят от сети, как повторить опыт и удалить стенд.

## 19. Собрать сдаваемый комплект и убрать ресурсы

Перед сдачей структура может выглядеть так:

```text
submission/
  report.pdf или report.docx
  presentation.pdf или presentation.pptx
  source/                 исходники, compose, pyproject, шаблоны, инструкция
  results/openstack/      check + три основных JSON/CSV
  results/yandex/         check + три основных JSON/CSV
  results/comparison.csv
  evidence/               отобранные скриншоты без секретов
```

Не копируй рабочую папку целиком: `.gitignore` защищает Git, но обычное создание
ZIP не обязано его учитывать. В архив не входят `.venv`, `.env`, `.env.openstack`,
`.env.yandex`, `student.ovpn`, private SSH keys, Terraform state и сохранённые
cloud credentials. Код и шаблоны передаются; реальные секреты настраиваются заново.

До защиты сохраняй необходимые ресурсы согласно правилам лаборатории. После защиты:

1. Сохрани и проверь локальный комплект результатов.
2. Убедись, что завершены опыты и все собственные UUID-ключи очищены; при ошибке
   очистки проверь только ключи данного `run_id`, не весь общий бакет.
3. На своей ВМ выполни `sudo docker compose down` из рабочей папки: данные volume
   останутся. `down -v` удаляет данные и не является обычной остановкой.
4. Когда стенд больше не нужен, удали только созданную для проекта ВМ и проверь
   оставшиеся boot volumes, floating IP, отдельные port/group/keypair по их ID.
   Остановка ВМ сама по себе не гарантирует прекращение всех расходов.
5. Удали отдельный тестовый бакет Yandex после проверки его содержимого, затем
   отзови созданный статический ключ и удали отдельный сервисный аккаунт, если он
   больше не нужен. Общий каталог или облако других студентов не удаляй.
6. Закрой SSH-туннель через Ctrl+C и отключи учебный VPN, если больше не используешь.

## 20. Если что-то не работает

| Симптом | Что проверить и где |
|---|---|
| `python`/`ssh` не найден | PATH/установку Python и OpenSSH Client на Windows |
| `ModuleNotFoundError: s3lab` | Корень проекта, `.venv` и `python -m pip install -e .` |
| Панель не открывается | Подключение VPN, адрес, DNS и доступность лаборатории |
| Ошибка TLS панели | Срок сертификата; исправление/правильный адрес у администратора |
| ВМ `ERROR` | Квоту, образ, flavor, boot volume и Log/Console в Horizon |
| SSH timeout | VPN-маршрут, fixed/floating IP, CIDR группы, готовность ВМ |
| `Permission denied (publickey)` | Ubuntu cloud image, пользователя `ubuntu`, свой ключ и выбранную keypair |
| `docker compose` не найден | На Ubuntu24 — установлен ли `docker-compose-v2`; на Windows — Docker Desktop |
| `docker compose pull` не проходит | Исходящие DNS/HTTPS ВМ, доступность registry, точность digest |
| Контейнер unhealthy | Приватные логи, время старта, диск; затем полноценный `check` |
| `bind ... address already in use` | Локальный порт8334 занят; выбери другой и одинаково измени туннель и endpoint |
| `EndpointConnectionError` | Туннель открыт, localhost8334 слушает, сервер работает, endpoint правильный |
| `AccessDenied`/403 в SDK | IAM, ключ, приватный бакет, выбранный файл, приоритет процессных `S3_*` |
| `SignatureDoesNotMatch` | Соответствие ID/секрета, регион, endpoint, время; не подменяй Host после подписи |
| `RequestTimeTooSkewed` | Системное время клиента/ВМ и синхронизацию времени |
| `NoSuchBucket` | Фактическое имя бакета и выбранный endpoint; создай бакет нужным способом |
| Анонимный GET возвращает200 | Бакет/объект публичный; исправь доступ и повтори `check` |
| Signed GET не проходит | Статический ключ разрешён, права, endpoint и время; URL не публикуй |
| `cleanup.errors` непуст | Сеть и DeleteObject, versioning/object lock; очисти только свои конкретные ключи |
| Измерения сильно скачут | Фоновые загрузки, VPN, сеть, серверная нагрузка; сохрани ошибки и повтори новую серию |

## 21. Необязательные маршруты

### Локальный пилот, если хочется отладиться до облачного доступа

Docker Desktop на Windows нужен только для этого пункта. Для основного маршрута
Docker работает на Ubuntu, а на Windows достаточно Python и SSH.

В Docker Desktop выбери Linux containers и дождись готовности движка. В PowerShell:

```powershell
docker info
docker compose version
$labLocalRoot = Join-Path $labSecretsDir 'local-stand'
New-Item -ItemType Directory -Force -Path (Join-Path $labLocalRoot 'scripts') | Out-Null
Copy-Item -LiteralPath scripts\init_env.py -Destination (Join-Path $labLocalRoot 'scripts\init_env.py')
.\.venv\Scripts\python.exe (Join-Path $labLocalRoot 'scripts\init_env.py')
docker compose --env-file "$labLocalRoot\.env" config --quiet
docker compose --env-file "$labLocalRoot\.env" up -d --wait --wait-timeout 180
.\.venv\Scripts\python.exe -m s3lab check --env-file "$labLocalRoot\.env" --output results/local/check.json
```

Генератор скопирован в отдельную папку, потому что создаёт `.env` относительно
своего местоположения. Так секрет локального пилота тоже не попадает в OneDrive.

Локальный endpoint — `http://127.0.0.1:8333`, OpenStack-туннель — 8334, поэтому
порты не конфликтуют. Ошибка `dockerDesktopLinuxEngine` означает, что Linux engine
Docker Desktop не готов. Локальный этап можно пропустить, если облачный стенд доступен.
Его результаты сохраняются отдельно и не включаются в сравнение облаков.

### Terraform вместо ручного создания ресурсов

Это **альтернатива шагам 6–7**, а не создание второй такой же ВМ после Horizon.
Подготовленные файлы — `infra/openstack/`. Нужны Terraform1.6–1.x и доступ к API.

1. Скачай в Horizon **Project → API Access → OpenStack RC / clouds.yaml**.
2. Возьми оттуда реальные auth URL, project/domain и region. URL панели не обязан
   совпадать с Keystone endpoint; не выдумывай его.
3. Настрой `OS_*` переменные или `OS_CLOUD` и приватный `clouds.yaml` по документации.
   Скачанный `.sh` OpenStack RC не выполняется как PowerShell-скрипт.
4. Скопируй `terraform.tfvars.example` в `terraform.tfvars`; подставь ID сети,
   Ubuntu24 image/flavor, путь к своему **публичному** ключу и правильный SSH CIDR.
   Пример `192.0.2.10/32` не является рабочим адресом. Для Windows можно указать
   абсолютный путь к ключу с прямыми слешами.
5. Из `infra/openstack` выполни по очереди `terraform init`, `terraform fmt -check`,
   `terraform validate`, `terraform plan -out=lab.tfplan`.
6. Проверь план: своя ВМ, ключ, группа, port и только при необходимости floating IP.
   Затем `terraform apply lab.tfplan`, `terraform output` и переход к шагу8.

Авторизация описана в [конфигурации OpenStack SDK](https://docs.openstack.org/openstacksdk/latest/user/config/configuration.html).
Пароль вводится локально, не сохраняется в командах с литералом, tfvars или отчёте.
`clouds.yaml`, RC, планы и state хранятся вне сдаваемого комплекта. Provider
закреплён на3.4.0; требуется проверить `terraform init/validate` в своей среде.
Факт наличия файлов ещё не подтверждает успешный `apply` на учебном стенде.

## 22. Когда работа готова

Работа готова к защите, когда одновременно выполнены четыре требования задания:

- Есть отчёт с проблемой, обзором публичных и сторонних решений, частным
  развёртыванием, реальной публичной практикой, результатами и ограничениями.
- Есть презентация теории, архитектуры, методики и подтверждённых выводов.
- Есть очищенный код, конфигурации, исходные данные измерений и инструкция,
  по которой другой человек может повторить результат со своими ключами.
- Подготовлено выступление и короткая демонстрация; цифры на слайдах совпадают
  с сохранёнными CSV/JSON.

Первое практическое действие после чтения: проверить установку клиента из шага3,
затем подключить VPN и войти в панель по шагу4. Дальше двигаться по порядку,
переходя к измерениям только после успешных функциональных проверок обоих стендов.
