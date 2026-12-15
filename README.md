# code-line-counter

Herramienta de línea de comandos que cuenta las **líneas de código, comentarios y líneas en blanco** de un proyecto, agrupadas por lenguaje. Escrita en Python puro (solo librería estándar).

## Características

- Detecta más de 30 lenguajes por extensión o nombre de archivo (`Python`, `JavaScript`, `TypeScript`, `Go`, `Rust`, `C/C++`, `Java`, `HTML`, `SQL`, `Dockerfile`, `Makefile`...).
- Distingue comentarios de línea (`#`, `//`, `--`) y de bloque (`/* */`, `<!-- -->`, docstrings `"""` de Python).
- Ignora por defecto carpetas como `.git`, `node_modules`, `venv`, `__pycache__`, `dist` o `build`.
- Omite archivos binarios automáticamente.
- Salida en tabla, JSON o CSV, ordenable por cualquier columna.
- Filtros por lenguaje y patrones glob de exclusión.

## Instalación

Requiere Python 3.8 o superior. No tiene dependencias externas.

```bash
git clone https://github.com/h1p4/code-line-counter.git
cd code-line-counter
```

## Uso

```bash
# Analizar la carpeta actual
python loc_counter.py

# Analizar uno o varios proyectos
python loc_counter.py ./mi_proyecto ../otro_proyecto
```

Ejemplo de salida:

```
Lenguaje    Archivos  Codigo  Comentarios  En blanco  Total
-----------------------------------------------------------
Python            12    1840          210        402   2452
JavaScript         5     610           45         98    753
-----------------------------------------------------------
TOTAL             17    2450          255        500   3205
```

### Opciones

| Opción | Descripción |
|---|---|
| `-f, --format {table,json,csv}` | Formato de salida (por defecto `table`). |
| `-s, --sort {code,comment,blank,files,total,name}` | Columna por la que ordenar. |
| `-e, --exclude PATRON` | Patrón glob de archivos o carpetas a ignorar (repetible). |
| `-l, --lang LENGUAJE` | Contar solo ese lenguaje (repetible). |
| `--no-default-excludes` | No ignorar `.git`, `node_modules`, `venv`, etc. |
| `-o, --output ARCHIVO` | Guardar el resultado en un archivo. |
| `--list-languages` | Mostrar lenguajes y extensiones soportados. |

### Más ejemplos

```bash
# Solo Python y TypeScript, ordenado por número de archivos
python loc_counter.py . --lang Python --lang TypeScript --sort files

# Excluir tests y archivos minificados
python loc_counter.py . -e tests -e "*.min.js"

# Exportar a JSON o CSV
python loc_counter.py . -f json -o stats.json
python loc_counter.py . -f csv  -o stats.csv
```

Códigos de salida: `0` éxito, `1` no se encontró código reconocido, `2` error de argumentos o de escritura.

## Limitaciones

El conteo es heurístico: no analiza cadenas de texto, así que un marcador de comentario dentro de un string (por ejemplo `"// no es comentario"`) se trata como comentario. Una línea que mezcla código y comentario cuenta como código. Las docstrings de Python se cuentan como comentarios.

## Tests

```bash
python -m unittest discover -s tests -v
```

Los tests usan directorios temporales y no acceden a la red.

## Licencia

[MIT](LICENSE) © 2026 h1p4
