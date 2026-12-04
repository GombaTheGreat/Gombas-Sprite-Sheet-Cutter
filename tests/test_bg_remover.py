import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

import bg_remover


class LucidaTests(unittest.TestCase):
    def test_remove_bg_lucida_uses_shared_birefnet_inference(self):
        image = Image.new("RGB", (2, 2), "white")
        expected = Image.new("RGBA", (2, 2), (1, 2, 3, 4))
        model = object()

        with (
            patch.object(bg_remover, "_load_lucida", return_value=(model, "cpu")) as load,
            patch.object(bg_remover, "_run_birefnet", return_value=expected) as run,
        ):
            result = bg_remover.remove_bg_lucida(image)

        self.assertIs(result, expected)
        load.assert_called_once_with()
        run.assert_called_once_with(image, model, "cpu")


class Ben3Tests(unittest.TestCase):
    def test_refuses_unverified_source_before_loading_weights(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "ben3.py"
            source.write_text("raise AssertionError('unverified code ran')", encoding="utf-8")
            with (
                patch.object(bg_remover, "_ben3_model", None),
                patch("huggingface_hub.hf_hub_download", return_value=str(source)) as download,
                self.assertRaisesRegex(RuntimeError, "code checksum does not match"),
            ):
                bg_remover.remove_bg_ben3(Image.new("RGB", (2, 2)))

            download.assert_called_once_with(
                bg_remover.BEN3_MODEL_ID, "ben3.py", revision=bg_remover.BEN3_REVISION, token=False,
            )


if __name__ == "__main__":
    unittest.main()
