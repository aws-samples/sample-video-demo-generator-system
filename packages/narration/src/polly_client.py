"""Amazon Polly integration with SSML markup and neural engine."""

import boto3
from aws_lambda_powertools import Logger

logger = Logger()
polly = boto3.client("polly")


class PollyClient:
    """Wrapper for Amazon Polly text-to-speech."""

    def __init__(self, voice_id: str = "Joanna", engine: str = "neural") -> None:
        self._voice_id = voice_id
        self._engine = engine

    def synthesize(self, text: str, speaking_rate: float = 1.0) -> tuple[bytes, int]:
        """Synthesize speech from text. Returns (audio_bytes, duration_ms)."""
        ssml = self._build_ssml(text, speaking_rate)

        response = polly.synthesize_speech(
            Text=ssml,
            TextType="ssml",
            OutputFormat="mp3",
            VoiceId=self._voice_id,
            Engine=self._engine,
        )

        audio = response["AudioStream"].read()
        # Estimate duration from audio size (mp3 ~128kbps)
        duration_ms = int(len(audio) / 16)  # rough estimate

        logger.info("Speech synthesized", voice=self._voice_id, text_len=len(text), audio_bytes=len(audio))
        return audio, duration_ms

    def _build_ssml(self, text: str, rate: float = 1.0) -> str:
        """Build SSML markup for natural speech."""
        rate_pct = f"{int(rate * 100)}%"
        return f"""<speak>
    <prosody rate="{rate_pct}">
        {text}
    </prosody>
</speak>"""

    def synthesize_with_breaks(self, text: str, pause_before: int = 0, pause_after: int = 0) -> tuple[bytes, int]:
        """Synthesize with pause breaks."""
        ssml_parts = ["<speak>"]
        if pause_before > 0:
            ssml_parts.append(f'<break time="{pause_before}ms"/>')
        ssml_parts.append(text)
        if pause_after > 0:
            ssml_parts.append(f'<break time="{pause_after}ms"/>')
        ssml_parts.append("</speak>")

        response = polly.synthesize_speech(
            Text="".join(ssml_parts),
            TextType="ssml",
            OutputFormat="mp3",
            VoiceId=self._voice_id,
            Engine=self._engine,
        )

        audio = response["AudioStream"].read()
        duration_ms = int(len(audio) / 16)
        return audio, duration_ms
