# Сборка отчета LaTeX

Основной исходник: `main.tex`.

Из каталога `report`:

```powershell
latexmk -lualatex -interaction=nonstopmode -halt-on-error main.tex
```

Для очистки служебных файлов:

```powershell
latexmk -c main.tex
```

Графики подключаются из `artifacts/figures`. Заполните на титульном листе
образовательную организацию, институт, кафедру, группу и преподавателя.
