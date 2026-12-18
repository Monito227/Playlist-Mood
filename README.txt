Playlist Mood — despliegue en Render (plan gratis)

1. Crea un repo nuevo en GitHub (ej. playlist-mood) y sube: server.py, Dockerfile, render.yaml, README.txt y la carpeta public/ con index.html (public/index.html).
2. En Render: New + -> Web Service -> elige el repo. Elige instancia Free.
3. Espera a que diga Live. Tu dirección será https://playlist-mood-xxxx.onrender.com

Limitaciones: lee los nombres de canciones desde la página pública/embed de Spotify sin token. Algunas playlists no exponen todos los nombres sin sesión; en ese caso la app avisa. La base SQLite es temporal en el plan gratis.
