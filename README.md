# cachai

Record once, see what every installed whisper model (the ones voxtype uses) transcribes, click the best one, and keep a scoreboard.

- `./cachai` starts the server on :47615 (if needed) and opens it as an Omarchy web app. Also in the app launcher as "cachai".
- Models come from `~/.local/share/voxtype/models/ggml-*.bin`; drop a new `.bin` there and reload.
- Each model is run via `voxtype -c <temp config> transcribe`, so results match the dictation daemon.
- Parallel runs split CPU threads between models, so timings are skewed; tick "sequential" for fair timings.
- Scoreboard lives in the browser's localStorage.
