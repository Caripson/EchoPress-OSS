# Optional transcription and review

These commands are independent of the podcast directory and the GitHub Pages example. Install `requirements-optional.txt` in a separate environment. Review your rights to process the audio and send transcript text to the provider before running them. External services can incur charges.

Set `PODCAST_RSS_URL` and `OPENAI_API_KEY` locally. Keep credentials and transcripts out of Git.

```sh
python -m echopress.cli transcribe
python -m echopress.cli review
python -m echopress.cli markdown
```

The tools read raw transcripts under `content/raw/`, write drafts under `content/processed/` and generate posts under `site/content/posts/`. Check generated text, quotations, dates and attribution before publication.

These optional commands are outside the automated Pages build. The retired local admin panel and its legacy queue worker are not part of this distribution.
