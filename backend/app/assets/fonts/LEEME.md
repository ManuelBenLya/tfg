# Tipografías del informe PDF

Las mismas que usa el panel: **Inter** (texto) y **JetBrains Mono** (cifras y etiquetas),
ambas con licencia SIL Open Font License 1.1 (`OFL-Inter.txt`, `OFL-JetBrainsMono.txt`).

Son instancias estáticas (Regular, SemiBold y Bold de Inter; Regular y Bold de JetBrains Mono)
generadas con fontTools (`fontTools.varLib.instancer`) a partir de las fuentes variables del
repositorio de Google Fonts (`ofl/inter/Inter[opsz,wght].ttf` y
`ofl/jetbrainsmono/JetBrainsMono[wght].ttf`). fpdf2 incrusta en cada PDF solo los glifos usados.
