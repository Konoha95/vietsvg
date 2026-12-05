# Examples

`broken-vietnamese.svg` imitates a typical image-to-SVG demo output:
artwork shrunk into the middle of a 1024×1024 canvas, one word with a
character that never occurs in Vietnamese (`Chiuë`), and stacked
diacritics (`Hằng`, `phở`) that need a careful check.

```bash
vietsvg check broken-vietnamese.svg
vietsvg finish broken-vietnamese.svg --render
echo '{"Chiuë": "Chiêu"}' > fixes.json
vietsvg finish broken-vietnamese.svg --fix fixes.json --render
```
