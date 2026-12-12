import tempfile
from pathlib import Path
import json
import re

import ollama
import pyautogui


# VISION CONFIGURATION

VISION_MODEL = "gemma4:12b"

MAX_RESPONSE_TOKENS = 512
_OCR_ENGINE = None
MIN_OCR_CONFIDENCE = 0.75


# Only the primary monitor is supported.
pyautogui.FAILSAFE = True


def capture_primary_screen():
    """Capture the primary monitor only and release rejected screenshots."""

    screenshot = None

    try:
        screenshot = pyautogui.screenshot()
        expected_size = pyautogui.size()

        if screenshot.size != expected_size:
            raise RuntimeError(
                "Screenshot dimensions do not match "
                "the primary monitor."
            )

        return screenshot

    except Exception as error:
        if screenshot is not None:
            try:
                screenshot.close()
            except Exception as close_error:
                print(f"[Screenshot cleanup warning] {close_error}")

        print(f"[Screen capture error] {error}")
        return None

def analyze_screen(question):
    """
    Analyze the primary monitor using local Gemma vision.

    Screenshots are temporarily saved and deleted afterward.
    No mouse or keyboard actions are performed.
    """

    if not isinstance(question, str) or not question.strip():
        return "Error: Please specify what to analyze."

    if len(question) > 2000:
        return "Error: Analysis question is too long."

    screenshot = capture_primary_screen()

    if screenshot is None:
        return "Error: Could not capture the primary monitor."

    image_path = None

    try:
        with tempfile.NamedTemporaryFile(
            suffix=".png",
            delete=False
        ) as temporary_file:
            image_path = Path(temporary_file.name)

        screenshot.save(image_path)

        response = ollama.chat(
            model=VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": question,
                    "images": [str(image_path)]
                }
            ],
            think=False,
            options={
                "temperature": 0,
                "num_predict": MAX_RESPONSE_TOKENS
            }
        )

        content = response["message"].get("content", "")

        if not isinstance(content, str) or not content.strip():
            return "Error: Vision model returned an empty response."

        return content.strip()

    except Exception as error:
        return f"Screen analysis failed: {error}"

    finally:
        if image_path is not None:
            image_path.unlink(missing_ok=True)

        screenshot.close()

def locate_control(window_title, control_label):
    """
    Locate a visible control using Gemma 4 and a cropped window.

    Coordinates are returned in absolute primary-monitor pixels.
    This function never performs mouse or keyboard actions.
    """

    if not isinstance(window_title, str) or not window_title.strip():
        return {"error": "A valid window title is required."}

    if not isinstance(control_label, str) or not control_label.strip():
        return {"error": "A control description is required."}

    if len(control_label) > 200:
        return {"error": "Control description is too long."}

    screenshot = None
    crop = None
    image_path = None

    try:
        # Locate the exact visible application window.
        from pywinauto import Desktop

        desktop = Desktop(backend="win32")

        matching_windows = []

        for candidate in desktop.windows():
            try:
                if (
                    candidate.is_visible()
                    and candidate.window_text().strip().casefold()
                    == window_title.strip().casefold()
                ):
                    matching_windows.append(candidate)
            except Exception:
                continue

        if len(matching_windows) != 1:
            return {
                "error": (
                    "Application window not found or ambiguous."
                ),
                "matches": len(matching_windows)
            }

        window = matching_windows[0]
        rect = window.rectangle()

        left = rect.left
        top = rect.top
        right = rect.right
        bottom = rect.bottom

        # Capture and validate primary monitor dimensions.
        screen_size = pyautogui.size()
        screen_width, screen_height = screen_size

        if (
            left < 0
            or top < 0
            or right > screen_width
            or bottom > screen_height
            or right <= left
            or bottom <= top
        ):
            return {"error": "Window is outside the primary monitor."}

        screenshot = capture_primary_screen()

        if screenshot is None:
            return {"error": "Could not capture primary monitor."}

        # Crop the selected application.
        crop = screenshot.crop(
            (left, top, right, bottom)
        )

        with tempfile.NamedTemporaryFile(
            suffix=".png",
            delete=False
        ) as temporary_file:
            image_path = Path(temporary_file.name)

        crop.save(image_path)

        prompt = f"""
Identify this specific control in the cropped application window:

{control_label}

Return ONLY one valid JSON object:

{{
    "label": "{control_label}",
    "bounding_box": [left, top, right, bottom],
    "confidence": 0.0
}}

IMPORTANT:
- Coordinates must be relative to this cropped image.
- Image dimensions are {crop.width} by {crop.height} pixels.
- The origin (0, 0) is the top-left corner.
- Return the visible control's complete bounding box.
- Do not use full-screen coordinates.
- Do not estimate coordinates for hidden controls.
- If the control is not clearly visible, use null for bounding_box.
- Never invent controls or coordinates.
"""

        response = ollama.chat(
            model=VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                    "images": [str(image_path)]
                }
            ],
            think=False,
            options={
                "temperature": 0,
                "num_predict": MAX_RESPONSE_TOKENS
            }
        )

        content = response["message"].get("content", "")

        if not isinstance(content, str) or not content.strip():
            return {"error": "Vision model returned an empty response."}

        # Extract JSON, including when Gemma adds Markdown fences.
        cleaned = content.strip()

        if cleaned.startswith("```"):
            cleaned = re.sub(
                r"^```(?:json)?\s*",
                "",
                cleaned,
                flags=re.IGNORECASE
            )
            cleaned = re.sub(r"\s*```$", "", cleaned)

        decoder = json.JSONDecoder()
        data = None

        for index, character in enumerate(cleaned):
            if character in "{[":
                try:
                    data, _ = decoder.raw_decode(cleaned[index:])
                    break
                except json.JSONDecodeError:
                    continue

        if isinstance(data, list):
            if len(data) != 1:
                return {"error": "Expected exactly one control result."}
            data = data[0]

        if not isinstance(data, dict):
            return {"error": "Invalid JSON response from vision model."}

        bbox = data.get("bounding_box")

        if bbox is None:
            return {
                "found": False,
                "label": control_label,
                "application_window": window_title
            }

        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            return {"error": "Invalid bounding box."}

        coordinates = []

        for value in bbox:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not __import__("math").isfinite(value)
            ):
                return {"error": "Invalid coordinate value."}

            coordinates.append(round(value))

        x1, y1, x2, y2 = coordinates

        # Reject invalid or out-of-window coordinates.
        if not (
            0 <= x1 < x2 <= crop.width
            and 0 <= y1 < y2 <= crop.height
        ):
            return {"error": "Detected control is outside the window."}

        # Convert crop coordinates to screen coordinates.
        screen_bbox = [
            left + x1,
            top + y1,
            left + x2,
            top + y2
        ]

        center = [
            (screen_bbox[0] + screen_bbox[2]) // 2,
            (screen_bbox[1] + screen_bbox[3]) // 2
        ]

        confidence = data.get("confidence")

        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1
        ):
            confidence = None

        return {
            "found": True,
            "label": str(data.get("label") or control_label),
            "application_window": window_title,
            "window_bounds": [left, top, right, bottom],
            "crop_size": [crop.width, crop.height],
            "relative_bounding_box": coordinates,
            "screen_bounding_box": screen_bbox,
            "screen_center": center,
            "confidence": confidence,
            "verified": False
        }

    except Exception as error:
        return {
            "error": f"Control localization failed: {error}"
        }

    finally:
        if image_path is not None:
            image_path.unlink(missing_ok=True)

        if crop is not None:
            crop.close()

        if screenshot is not None:
            screenshot.close()

def get_ocr_engine():
    """Initialize RapidOCR once and reuse it."""

    global _OCR_ENGINE

    if _OCR_ENGINE is None:
        from rapidocr import RapidOCR
        _OCR_ENGINE = RapidOCR()

    return _OCR_ENGINE

def locate_text_control(
    window_title,
    target_text,
    occurrence=None,
    min_confidence=MIN_OCR_CONFIDENCE
):
    """
    Locate visible text using RapidOCR.

    occurrence is 1-based and handles duplicate labels.
    No mouse or keyboard actions are performed.
    """

    if not isinstance(window_title, str) or not window_title.strip():
        return {"error": "Valid window title required."}

    if not isinstance(target_text, str) or not target_text.strip():
        return {"error": "Valid target text required."}

    if len(target_text) > 200:
        return {"error": "Target text is too long."}

    if occurrence is not None:
        if (
            isinstance(occurrence, bool)
            or not isinstance(occurrence, int)
            or not 1 <= occurrence <= 10
        ):
            return {"error": "Occurrence must be between 1 and 10."}

    if (
        isinstance(min_confidence, bool)
        or not isinstance(min_confidence, (int, float))
        or not 0 <= min_confidence <= 1
    ):
        return {"error": "Invalid confidence threshold."}

    from pywinauto import Desktop
    import math

    screenshot = None
    crop = None
    image_path = None

    try:
        # Find exactly one visible application window.
        desktop = Desktop(backend="win32")

        candidates = []

        for candidate in desktop.windows():
            try:
                if (
                    candidate.is_visible()
                    and candidate.window_text().strip().casefold()
                    == window_title.strip().casefold()
                ):
                    candidates.append(candidate)
            except Exception:
                continue

        if len(candidates) != 1:
            return {
                "error": "Window not found or ambiguous.",
                "matches": len(candidates)
            }

        window = candidates[0]
        rect = window.rectangle()

        left, top = rect.left, rect.top
        right, bottom = rect.right, rect.bottom

        screen_width, screen_height = pyautogui.size()

        # Restrict detection to the primary monitor.
        if not (
            0 <= left < right <= screen_width
            and 0 <= top < bottom <= screen_height
        ):
            return {"error": "Window outside primary monitor."}

        screenshot = capture_primary_screen()

        if screenshot is None:
            return {"error": "Screenshot capture failed."}

        crop = screenshot.crop(
            (left, top, right, bottom)
        )

        with tempfile.NamedTemporaryFile(
            suffix=".png",
            delete=False
        ) as temporary_file:
            image_path = Path(temporary_file.name)

        crop.save(image_path)

        # Run OCR.
        engine = get_ocr_engine()
        result = engine(str(image_path))

        if (
            result is None
            or result.txts is None
            or result.boxes is None
            or result.scores is None
        ):
            return {"error": "OCR returned no usable results."}

        detections = []

        for text, score, box in zip(
            result.txts,
            result.scores,
            result.boxes
        ):
            if not isinstance(text, str):
                continue

            if (
                not isinstance(score, (int, float))
                or isinstance(score, bool)
                or not math.isfinite(score)
            ):
                continue

            if score < min_confidence:
                continue

            # Exact case-insensitive text matching.
            if text.strip().casefold() != target_text.strip().casefold():
                continue

            points = (
                box.tolist()
                if hasattr(box, "tolist")
                else list(box)
            )

            if len(points) != 4:
                continue

            coordinates = []

            valid_box = True

            for point in points:
                if len(point) < 2:
                    valid_box = False
                    break

                x, y = point[0], point[1]

                if (
                    not isinstance(x, (int, float))
                    or not isinstance(y, (int, float))
                    or not math.isfinite(x)
                    or not math.isfinite(y)
                ):
                    valid_box = False
                    break

                coordinates.append((x, y))

            if not valid_box:
                continue

            x1 = round(min(p[0] for p in coordinates))
            y1 = round(min(p[1] for p in coordinates))
            x2 = round(max(p[0] for p in coordinates))
            y2 = round(max(p[1] for p in coordinates))

            if not (
                0 <= x1 < x2 <= crop.width
                and 0 <= y1 < y2 <= crop.height
            ):
                continue

            screen_box = [
                left + x1,
                top + y1,
                left + x2,
                top + y2
            ]

            center = [
                (screen_box[0] + screen_box[2]) // 2,
                (screen_box[1] + screen_box[3]) // 2
            ]

            detections.append({
                "text": text,
                "confidence": float(score),
                "relative_bounding_box": [x1, y1, x2, y2],
                "screen_bounding_box": screen_box,
                "screen_center": center
            })

        # Order matches from top to bottom, then left to right.
        detections.sort(
            key=lambda item: (
                item["relative_bounding_box"][1],
                item["relative_bounding_box"][0]
            )
        )

        # Never guess when duplicate labels are present.
        if occurrence is None and len(detections) > 1:
            return {
                "found": False,
                "ambiguous": True,
                "target": target_text,
                "occurrences_found": len(detections),
                "matches": detections
            }

        if not detections:
            return {
                "found": False,
                "target": target_text,
                "occurrences_found": 0
            }

        if occurrence is None:
            selected = detections[0]
            selected_occurrence = 1

        else:
            if len(detections) < occurrence:
                return {
                    "found": False,
                    "target": target_text,
                    "occurrences_found": len(detections),
                    "requested_occurrence": occurrence
                }

            selected = detections[occurrence - 1]
            selected_occurrence = occurrence

        return {
            "found": True,
            "method": "RapidOCR",
            "application_window": window_title,
            "target": target_text,
            "occurrence": selected_occurrence,
            "occurrences_found": len(detections),
            **selected,
            "verified": False
        }

    except Exception as error:
        return {
            "error": f"OCR localization failed: {error}"
        }

    finally:
        if image_path is not None:
            image_path.unlink(missing_ok=True)

        if crop is not None:
            crop.close()

        if screenshot is not None:
            screenshot.close()