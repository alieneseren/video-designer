"""Unit tests for semantic_shorts_slicer.py (Step 4 verification)."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from modules.semantic_shorts_slicer import (
    build_sentence_units,
    select_semantic_shorts,
)


def _make_words(sentences_spec):
    """Build synthetic word timestamps from `(start, gap_per_word, text)` specs."""
    words = []
    for t0, word_dur, text in sentences_spec:
        t = t0
        for tok in text.split():
            words.append({"word": tok, "start": round(t, 3), "end": round(t + word_dur, 3)})
            t += word_dur + 0.04
    return words


class TestSemanticShortsSlicer(unittest.TestCase):
    def test_sentence_grouping_preserves_complete_sentences_and_silences(self):
        words = _make_words([
            (0.5, 0.35, "Saat sıfır üç on yedide boğazda bir silah patladı."),
            (4.8, 0.35, "Ve sonra her şey altmış saniye geri sardı!"),
            (8.6, 0.35, "Selin kırmızı alarmı o gece fark etti?"),
        ])
        silences = [(3.4, 4.7), (7.6, 8.5)]
        sents = build_sentence_units(words, silences=silences)

        self.assertEqual(len(sents), 3)
        self.assertTrue(sents[0]["text"].endswith("patladı."))
        self.assertGreaterEqual(sents[0]["pause_after"], 0.75)
        self.assertTrue(sents[1]["text"].endswith("sardı!"))
        self.assertTrue(sents[2]["text"].endswith("etti?"))

    def test_select_semantic_shorts_no_overlap_and_complete_arcs(self):
        # 120s synthetic dialogue across 4 clear scenes separated by silences & cuts
        specs = [
            (0.4, 0.42, "Dur Demir, sakın arkanı dönme!"),
            (3.2, 0.42, "Yılların kardeşliği tek bir kurşunla bitti mi Cihan?"),
            (8.0, 0.42, "Ve bunun hesabını Konsey verecek."),
            (11.5, 0.42, "Göğsümde yara yok ama sıcak kovan elimde parlıyor!"),
            (29.5, 0.44, "Neden zaman altmış saniye geriye aktı?"),
            (34.0, 0.44, "Çünkü Kronos Yedi çekirdeğinde kırmızı alarm yanıyor."),
            (39.5, 0.44, "Asaf Bey kayıtları sildiğini sanıyor ama sistem sızdırıyor!"),
            (61.0, 0.44, "Arabaya bin Demir, konsey seni aramadan gitmeliyiz!"),
            (66.5, 0.44, "Ama neden beni infaz etmedin?"),
            (70.5, 0.44, "Yarın gece tüm İstanbul kırk sekiz saat geri sarılacak!"),
            (92.0, 0.44, "Masaya tam altmış saniye geç kaldın evlat!"),
            (96.5, 0.44, "İki çayımız hala masada dumanı üstünde bekliyor."),
        ]
        words = _make_words(specs)
        silences = [(27.8, 29.4), (58.0, 60.8), (89.5, 91.9), (105.0, 108.0)]
        cuts = [29.0, 60.0, 91.5]
        sents = build_sentence_units(words, silences=silences)

        clips = select_semantic_shorts(
            sents,
            total_dur=112.0,
            count=3,
            lang="tr",
            video_title="KARA SAAT Bölüm 1",
            silences=silences,
            scene_cuts=cuts,
            use_llm=False,
        )

        self.assertEqual(len(clips), 3)
        # Non-overlapping, ordered, meaningful hook titles, sentence-terminal snippets
        for i, c in enumerate(clips):
            self.assertGreater(c["duration"], 6.0)
            self.assertLessEqual(c["end"], 112.0)
            self.assertNotIn("Part ", c["hook_title"])
            self.assertRegex(c["snippet"].strip(), r"[.!?…]$")
            first_word = c["snippet"].split()[0].lower().strip(",.!?")
            self.assertNotIn(first_word, {"ve", "ama", "çünkü", "fakat"})
            if i > 0:
                self.assertGreaterEqual(c["start"], clips[i - 1]["end"] - 0.5)

    def test_dangling_conjunction_rejected_when_alternative_start_exists(self):
        words = _make_words([
            (0.5, 0.45, "Ve sonra adam dışarı çıktı."),
            (3.2, 0.45, "Asıl büyük sır tam burada başladı!"),
            (7.5, 0.45, "Kasanın içindeki saat sıfır üç on yediyi gösteriyordu."),
            (13.0, 0.45, "Herkes gerçeği öğrendiğinde iş işten geçmişti."),
        ])
        sents = build_sentence_units(words)
        clips = select_semantic_shorts(sents, total_dur=22.0, count=1, lang="tr", use_llm=False)
        self.assertEqual(len(clips), 1)
        self.assertFalse(clips[0]["snippet"].lower().startswith("ve "))

    def test_short_video_duration_adaptation_yields_all_requested_clips(self):
        specs = [
            (0.5 + idx * 7.5, 0.4, f"Cümle numarası {idx + 1} burada net bir fikir anlatır!")
            for idx in range(10)
        ]
        sents = build_sentence_units(_make_words(specs))
        clips = select_semantic_shorts(sents, total_dur=78.0, count=3, lang="tr", use_llm=False)
        self.assertEqual(len(clips), 3)

    def test_scene_silence_fallback_when_no_speech(self):
        clips = select_semantic_shorts(
            sentences=[],
            total_dur=120.0,
            count=3,
            lang="tr",
            video_title="Müzik",
            silences=[(35.0, 36.0), (74.0, 75.5)],
            scene_cuts=[35.5, 74.8],
            use_llm=False,
        )
        self.assertEqual(len(clips), 3)
        self.assertEqual(clips[0]["selector_mode"], "scene_silence_snap")


if __name__ == "__main__":
    unittest.main()
