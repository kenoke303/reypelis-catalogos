# Catálogos Rey Pelis

Publica títulos, carátulas, años y valoraciones. No publica URLs temporales de video, cookies ni credenciales. El release es `reypelis-catalogos` y los archivos son `peliculas.json` y `series.json`.

La primera ejecución y la semanal son completas; las demás miran las primeras diez páginas y conservan la información anterior. Se registra cada página procesada para ver el avance. El proyecto detiene la actualización si el sitio la rechaza o la estructura deja de coincidir. La publicación se hace solamente cuando ambos catálogos se han generado. La carga inicial puede tardar más de media hora. GitHub Actions debe estar habilitado y tener permiso `contents: write`.

Para una actualización manual, abrir Actions → Actualizar catálogos Rey Pelis → Run workflow. Elegir `completo` si se necesita reconstruir la lista. La disponibilidad real de la página y la reproducción nativa deben comprobarse por separado.
