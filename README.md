# S3-совместимые сервисы

Сравниваются Yandex Object Storage и SeaweedFS на виртуальной машине OpenStack.

Начинать с [полного пошагового алгоритма](docs/ALGORITHM.md).
В нём разделены действия в Windows PowerShell, панели OpenStack, Ubuntu и Yandex Cloud.
Есть команды, критерии успеха, разбор ошибок и содержание отчёта и презентации.

Дополнительно: [план](PLAN.md) и [протокол эксперимента](docs/experiment-protocol.md).

## Материалы

- [Отчет в PDF](output/pdf/Отчет_объектные_хранилища_Рината_Попова.pdf) и [исходник LaTeX](report/main.tex).
- [Презентация](artifacts/final/Презентация_Объектные_хранилища.pptx).
- [Код S3-клиента](src/s3lab), [Docker Compose](compose.yaml), [шаблоны OpenStack](infra/openstack) и [скрипты](scripts) для повторения результата.
- [Исходные результаты двух стендов](results) и [пошаговый алгоритм](docs/ALGORITHM.md).

По состоянию на 19 ноября 2026 года частный стенд развёрнут на виртуальной машине
Ubuntu 24.04 в учебном OpenStack, а публичный — в Yandex Object Storage.
Оба прошли функциональную проверку и по три основных запуска. Исходные JSON/CSV,
сводки и общая сравнительная таблица находятся в `results/`.
