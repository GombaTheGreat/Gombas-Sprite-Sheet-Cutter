import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image, ImageDraw

import app


class MethodControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.toggle = staticmethod(
            next(
                block_fn.fn
                for block_fn in app.demo.fns.values()
                if getattr(block_fn.fn, "__name__", "") == "toggle_method_controls"
            )
        )
        cls.toggle_defringe = staticmethod(
            next(
                block_fn.fn
                for block_fn in app.demo.fns.values()
                if getattr(block_fn.fn, "__name__", "") == "toggle_defringe_controls"
            )
        )

    def test_switching_method_hides_and_resets_all_defringe_controls(self):
        updates = self.toggle("Lucida")

        self.assertEqual(len(updates), 8)
        self.assertFalse(updates[0]["visible"])
        self.assertFalse(updates[1]["value"])
        self.assertFalse(updates[2]["visible"])
        self.assertFalse(updates[3]["visible"])
        self.assertFalse(updates[4]["visible"])
        self.assertFalse(updates[5]["visible"])
        self.assertIs(updates[6], False)
        self.assertEqual(updates[7]["value"], 0)

    def test_ai_method_shows_model_dropdown(self):
        updates = self.toggle("AI / rembg")
        self.assertTrue(updates[0]["visible"])

    def test_disabling_defringe_hides_custom_sampler_and_resets_state(self):
        updates = self.toggle_defringe(False, "Custom")

        self.assertFalse(updates[0]["visible"])
        self.assertFalse(updates[1]["visible"])
        self.assertFalse(updates[2]["visible"])
        self.assertFalse(updates[3]["visible"])
        self.assertIs(updates[4], False)

    def test_enabling_custom_defringe_shows_sampler_button_but_not_image(self):
        updates = self.toggle_defringe(True, "Custom")

        self.assertTrue(updates[0]["visible"])
        self.assertTrue(updates[1]["visible"])
        self.assertTrue(updates[2]["visible"])
        self.assertFalse(updates[3]["visible"])
        self.assertIs(updates[4], False)

    def test_auto_merge_slider_reaches_400_pixels(self):
        self.assertEqual(app.merge_distance_slider.maximum, 400)

    def test_minimum_size_controls_use_width_and_height(self):
        self.assertEqual(app.min_width_slider.label, "Minimum sprite width (px)")
        self.assertEqual(app.min_height_slider.label, "Minimum sprite height (px)")
        self.assertEqual(app.min_width_slider.maximum, 512)
        self.assertEqual(app.min_height_slider.maximum, 512)

    def test_process_status_lists_detected_crop_dimensions_before_resize(self):
        with TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sheet.png"
            image = Image.new("RGBA", (64, 40), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.rectangle((2, 2, 21, 31), fill=(255, 0, 0, 255))
            draw.rectangle((40, 7, 49, 26), fill=(0, 255, 0, 255))
            image.save(path)

            _, status, zip_path, _ = app.process(
                [str(path)],
                bg_method="Skip (already transparent)",
                ai_model="isnet-anime",
                do_defringe=False,
                defringe_hex="#ffffff",
                defringe_strength=1.0,
                defringe_spread=0,
                refine_smooth=0,
                refine_expand=0,
                refine_feather=0.0,
                min_width=1,
                min_height=1,
                padding=0,
                merge_distance=0,
                do_resize=True,
                target_size=32,
                preview_bg="black",
            )

            if zip_path is not None:
                Path(zip_path).unlink()

        self.assertIn(
            "Detected crop sizes before resize (W×H px): #1 20×30, #2 10×20",
            status,
        )


class DetectionControlsTests(unittest.TestCase):
    def test_ben3_is_an_optional_method_that_uses_the_cutter_pipeline(self):
        label = "BEN3"
        image = Image.new("RGB", (40, 40), "white")
        cutout = Image.new("RGBA", image.size)
        ImageDraw.Draw(cutout).rectangle((5, 6, 24, 25), fill=(20, 30, 40, 255))

        with patch.object(app, "remove_bg_ben3", return_value=cutout, create=True) as remove:
            _, sprites, _, boxes = app._process_one(
                image, label, "", False, "#ffffff", 1.0, 0, 0, 0, 0.0,
                8, 8, 0, 0, False, 128, "black",
            )

        self.assertEqual(boxes, [(5, 6, 25, 26)])
        self.assertEqual(sprites[0].tobytes(), cutout.crop(boxes[0]).tobytes())
        remove.assert_called_once_with(image)
        self.assertIn(label, [value for _, value in app.bg_method.choices])
        self.assertEqual(app.bg_method.value, "ToonOut (recommended) ⭐")

    def test_alpha_cutoff_splits_crops_without_changing_exported_pixels(self):
        process_button_handler = next(
            block_fn
            for block_fn in app.demo.fns.values()
            if getattr(block_fn.fn, "__name__", "") == "process_with_preset"
        )
        cutoff_label = "Detection alpha cutoff"
        image = Image.new("RGBA", (112, 80))
        draw = ImageDraw.Draw(image)
        draw.rectangle((4, 4, 23, 23), fill=(255, 0, 0, 255))
        draw.rectangle((64, 4, 83, 23), fill=(0, 255, 0, 255))
        draw.line((24, 10, 63, 10), fill=(50, 60, 70, 1))
        draw.rectangle((40, 40, 59, 59), fill=(50, 60, 70, 1))
        draw.point((3, 10), fill=(80, 90, 100, 2))

        with TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sheet.png"
            image.save(path)
            inputs = {
                app.inp_files._id: [str(path)],
                app.bg_method._id: "Skip (already transparent)",
                app.padding_slider._id: 1,
                app.do_resize._id: False,
            }
            cutoff = next(
                (component for component in process_button_handler.inputs
                 if component.label == cutoff_label),
                None,
            )
            if cutoff is not None:
                inputs[cutoff._id] = 1
            _, status, zip_path, sheet_data = process_button_handler.fn(*[
                inputs.get(component._id, component.value)
                for component in process_button_handler.inputs
            ])
            if zip_path is not None:
                self.addCleanup(Path(zip_path).unlink)

            expected_boxes = [(2, 3, 25, 25), (63, 3, 85, 25)]
            self.assertEqual(sheet_data[0][1], expected_boxes)
            self.assertIn("2 total sprites", status)
            self.assertEqual(cutoff.value, 0)
            with ZipFile(zip_path) as archive:
                self.assertEqual(len(archive.namelist()), 2)
                for name, box in zip(archive.namelist(), expected_boxes):
                    with archive.open(name) as member, Image.open(member) as sprite:
                        self.assertEqual(sprite.tobytes(), image.crop(box).tobytes())


if __name__ == "__main__":
    unittest.main()
