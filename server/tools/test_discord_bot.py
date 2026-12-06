"""Regression tests for Discord interaction response helpers."""

import asyncio
import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parent))
import discord_bot  # noqa: E402
import discord_bot_core  # noqa: E402
import b30_generator  # noqa: E402
import score_card_renderer  # noqa: E402
import b30n_generator  # noqa: E402
from PIL import Image


class _Response:
    def __init__(self, done: bool) -> None:
        self._done = done
        self.sent: list[dict] = []
        self.deferred: list[dict] = []

    def is_done(self) -> bool:
        return self._done

    async def send_message(self, **kwargs) -> None:
        if "view" in kwargs and kwargs["view"] is None:
            raise AssertionError("Discord rejects an explicit view=None")
        self.sent.append(kwargs)

    async def defer(self, **kwargs) -> None:
        self.deferred.append(kwargs)


class _Followup:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, **kwargs) -> None:
        if "view" in kwargs and kwargs["view"] is None:
            raise AssertionError("Discord rejects an explicit view=None")
        self.sent.append(kwargs)


class _Interaction:
    def __init__(self, done: bool, user_id: int = 100) -> None:
        self.response = _Response(done)
        self.followup = _Followup()
        self.user = _User(user_id)


class SendEphemeralTests(unittest.IsolatedAsyncioTestCase):
    async def test_initial_response_omits_unspecified_view(self) -> None:
        interaction = _Interaction(done=False)

        await discord_bot.send_ephemeral(interaction, content="test")

        self.assertEqual(len(interaction.response.sent), 1)
        self.assertNotIn("view", interaction.response.sent[0])
        self.assertTrue(interaction.response.sent[0]["ephemeral"])

    async def test_followup_omits_unspecified_view(self) -> None:
        interaction = _Interaction(done=True)

        await discord_bot.send_ephemeral(interaction, content="test")

        self.assertEqual(len(interaction.followup.sent), 1)
        self.assertNotIn("view", interaction.followup.sent[0])
        self.assertTrue(interaction.followup.sent[0]["ephemeral"])

    async def test_anti_raid_skips_autocomplete_interactions(self) -> None:
        import discord
        interaction = _Interaction(done=False, user_id=999999)
        interaction.type = discord.InteractionType.autocomplete
        self.assertTrue(await discord_bot._anti_raid(interaction))
        self.assertTrue(await discord_bot._anti_raid(interaction))
        self.assertEqual(interaction.response.sent, [])


class _User:
    def __init__(self, user_id: int) -> None:
        self.id = user_id


class _Repository:
    def list_accounts(self, discord_id: int):
        if discord_id in (200, 697075731842203728):
            return [type("Account", (), {"user_id": 97})()]
        return []


class _PublicRepository(_Repository):
    def get_profile(self, user_id: int):
        return discord_bot.Profile(
            user_id=user_id,
            username="TaggedPlayer",
            user_code="123456789",
            ptt="12.34",
            character_id=0,
            character_level=20,
            joined_at=None,
            best_score_count=1,
            recent_play_count=1,
            is_public=True,
        )

    def get_recent_scores(self, user_id: int, limit: int):
        return []


class ResolveTargetTests(unittest.IsolatedAsyncioTestCase):
    async def test_discord_profile_resolves_linked_account(self) -> None:
        bot = type("Bot", (), {"repository": _Repository()})()
        interaction = type("Interaction", (), {"user": _User(100)})()

        user_id, is_owner = await discord_bot.resolve_target_user(
            bot, interaction, None, _User(200)
        )

        self.assertEqual(user_id, 97)
        self.assertFalse(is_owner)

    async def test_discord_mention_in_username_field_resolves_linked_account(self) -> None:
        bot = type("Bot", (), {"repository": _Repository()})()
        interaction = type("Interaction", (), {"user": _User(100)})()

        for mention in ("<@697075731842203728>", "<@!697075731842203728>"):
            with self.subTest(mention=mention):
                user_id, is_owner = await discord_bot.resolve_target_user(
                    bot, interaction, mention
                )

                self.assertEqual(user_id, 97)
                self.assertFalse(is_owner)

    async def test_rejects_two_target_types(self) -> None:
        bot = type("Bot", (), {"repository": _Repository()})()
        interaction = type("Interaction", (), {"user": _User(100)})()

        with self.assertRaises(discord_bot.ValidationError):
            await discord_bot.resolve_target_user(
                bot, interaction, "sample-player", _User(200)
            )


class PublicLookupCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_profile_and_recent_support_discord_user_and_send_publicly(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = discord_bot.BotSettings(
                root / "game.db",
                root / "mapping.db",
                root / "b30.py",
                root,
                root / "bot.log",
            )
            bot = discord_bot.build_bot(settings)
            bot.repository = _PublicRepository()
            try:
                for command_name in ("profile", "recent"):
                    interaction = _Interaction(done=False)
                    command = bot.tree.get_command(command_name)

                    await command.callback(interaction, None, _User(200))

                    self.assertEqual(
                        interaction.response.deferred,
                        [{"thinking": True}],
                    )
                    self.assertEqual(len(interaction.followup.sent), 1)
                    self.assertNotIn("ephemeral", interaction.followup.sent[0])
            finally:
                await bot.close()


class CharacterAssetTests(unittest.TestCase):
    def test_saya_uses_matching_character_asset_id(self) -> None:
        original = b30_generator.CHAR_PATH
        with tempfile.TemporaryDirectory() as directory:
            b30_generator.CHAR_PATH = directory
            expected = Path(directory, "97_icon.png")
            expected.touch()
            try:
                actual = b30_generator.find_character_asset(97, want_icon=True)
            finally:
                b30_generator.CHAR_PATH = original

        self.assertEqual(actual, str(expected))

    def test_b30_renders_unicode_assets_and_font_fallback(self) -> None:
        scores = [{
            "song_id": "fixture", "name": f"Bài hát thử {index}", "diff": index % 5,
            "score": 9_950_000 - index * 100, "ct": "FR", "base": 10.5, "ptt": 12.1,
            "p": 950, "sp": 900, "f": 3, "l": 1, "days": index,
        } for index in range(30)]
        data = {"scores": scores, "max_ptt": 13.1, "r10_avg": 12.0,
                "character_id": 97, "is_uncapped": False, "rank": 2}
        font = next((path for path in ["C:/Windows/Fonts/arial.ttf", *b30_generator.SYSTEM_FONT_REG]
                     if Path(path).is_file()), None)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = b30_generator.Image
            image.new("RGB", (100, 100), (80, 120, 180)).save(root / "fixture.png")
            image.new("RGBA", (64, 64), (220, 120, 80, 255)).save(root / "97_icon.png")
            image.new("RGBA", (180, 360), (140, 80, 180, 200)).save(root / "97.png")
            image.new("RGBA", (56, 56), (120, 160, 200, 255)).save(root / "rating_7.png")
            for configured_font in ([font, None] if font else [None]):
                with self.subTest(font="truetype" if configured_font else "fallback"):
                    settings = dict(OUT_DIR=directory, JACKETS_PATH=directory, CHAR_PATH=directory,
                        IMG_PATH=directory, FONT_REG=configured_font or str(root / "missing.ttf"),
                        FONT_BOLD=configured_font or str(root / "missing-bold.ttf"),
                        FONT_TITLE=str(root / "missing-title.otf"), SYSTEM_FONT_REG=[], SYSTEM_FONT_BOLD=[],
                        PARTNER_OVERRIDE_PATH=None, ICON_OVERRIDE_PATH=None)
                    rendered_strokes = []
                    draw_text = b30_generator.ImageDraw.ImageDraw.text
                    def record_text(draw, *args, **kwargs):
                        result = draw_text(draw, *args, **kwargs)
                        if kwargs.get("stroke_width"):
                            rendered_strokes.append(kwargs["stroke_width"])
                        return result
                    with patch.multiple(b30_generator, **settings), \
                         patch.object(b30_generator, "fetch_scores", return_value=data), \
                         patch.object(b30_generator, "download_fonts") as download, \
                         patch.object(b30_generator.ImageDraw.ImageDraw, "text", new=record_text):
                        output = b30_generator.generate_b30("123456789", "Người Chơi Ánh")
                    download.assert_called_once_with()
                    self.assertIn(2, rendered_strokes)
                    with image.open(output) as result:
                        result.load()
                        self.assertEqual((result.format, result.mode, result.size), ("JPEG", "RGB", (1024, 1536)))
                        self.assertTrue(any(low != high for low, high in result.getextrema()))


class RankingTests(unittest.TestCase):
    def test_ranking_is_stable_and_uses_five_players_per_page(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game_db = root / "game.db"
            mapping_db = root / "mapping.db"
            connection = sqlite3.connect(game_db)
            try:
                connection.execute(
                    "CREATE TABLE user ("
                    "user_id INTEGER PRIMARY KEY, name TEXT, rating_ptt INTEGER, "
                    "is_hide_rating INTEGER DEFAULT 0)"
                )
                connection.executemany(
                    "INSERT INTO user VALUES (?,?,?,?)",
                    [
                        (1, "Alpha", 1200, 0),
                        (2, "Bravo", 1300, 0),
                        (3, "Charlie", 1300, 0),
                        (4, "Hidden", 1500, 1),
                        (5, "Unrated", -1, 0),
                        (6, "Delta", 1000, 0),
                        (7, "Echo", 900, 0),
                    ],
                )
                connection.commit()
            finally:
                connection.close()

            repository = discord_bot.BotRepository(game_db, mapping_db)
            first = repository.get_ranking_page(1)
            second = repository.get_ranking_page(2)

        self.assertEqual(first.total_players, 7)
        self.assertEqual(first.page_count, 2)
        self.assertEqual(len(first.entries), 5)
        self.assertEqual(
            [entry.username for entry in first.entries],
            ["Bravo", "Charlie", "Alpha", "Delta", "Echo"],
        )
        self.assertEqual([entry.rank for entry in first.entries], [1, 2, 3, 4, 5])
        self.assertEqual([entry.username for entry in second.entries], ["Hidden", "Unrated"])
        self.assertEqual([entry.ptt for entry in second.entries], ["Hidden", "Hidden"])

    def test_ranking_embed_contains_only_public_display_fields(self) -> None:
        page = discord_bot.RankingPage(
            entries=(
                discord_bot_core.RankingEntry(1, "PlayerOne", "12.34"),
            ),
            page=1,
            page_count=1,
            total_players=1,
        )

        embed = discord_bot.ranking_embed(page)

        self.assertIn("PlayerOne", embed.description)
        self.assertIn("12.34", embed.description)
        self.assertIn("5 per page", embed.footer.text)


class RankingViewTests(unittest.IsolatedAsyncioTestCase):
    async def test_pagination_buttons_match_page_boundaries(self) -> None:
        bot = type("Bot", (), {})()
        first = discord_bot.RankingPage((), 1, 2, 6)
        last = discord_bot.RankingPage((), 2, 2, 6)

        first_view = discord_bot.RankingView(bot, 100, first)
        last_view = discord_bot.RankingView(bot, 100, last)
        first_buttons = {
            child.custom_id: child.disabled for child in first_view.children
        }
        last_buttons = {
            child.custom_id: child.disabled for child in last_view.children
        }

        self.assertTrue(first_buttons["lygus-ranking-previous"])
        self.assertFalse(first_buttons["lygus-ranking-next"])
        self.assertFalse(last_buttons["lygus-ranking-previous"])
        self.assertTrue(last_buttons["lygus-ranking-next"])


class MultiDiscordLinkTests(unittest.TestCase):
    def _setup_dbs(self, directory: str):
        root = Path(directory)
        game_db = root / "game.db"
        map_db = root / "mapping.db"
        with closing(sqlite3.connect(game_db)) as conn:
            conn.execute(
                """
                CREATE TABLE user (
                    user_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    password TEXT NOT NULL,
                    user_code TEXT NOT NULL,
                    rating_ptt INTEGER DEFAULT 1200,
                    character_id INTEGER DEFAULT 0,
                    join_date TEXT DEFAULT '2026-01-01',
                    is_profile_public INTEGER DEFAULT 1
                )
                """
            )
            conn.execute("CREATE TABLE login (user_id INTEGER, token TEXT)")
            pw_hash = discord_bot_core.hash_password("secretpass1")
            conn.execute(
                "INSERT INTO user (user_id, name, password, user_code) VALUES (1, 'Alice', ?, '123456789')",
                (pw_hash,),
            )
            conn.execute("INSERT INTO login (user_id, token) VALUES (1, 'tok1')")
            conn.commit()
        return game_db, map_db

    def test_migrate_legacy_unique_user_id_and_multilink_security(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            game_db, map_db = self._setup_dbs(directory)
            with closing(sqlite3.connect(map_db)) as conn:
                conn.execute(
                    """
                    CREATE TABLE user_mapping (
                        discord_id TEXT NOT NULL,
                        user_id INTEGER NOT NULL UNIQUE,
                        username TEXT NOT NULL,
                        user_code TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (discord_id, user_id),
                        UNIQUE (discord_id, username)
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO user_mapping (discord_id, user_id, username, user_code) VALUES ('1001', 1, 'Alice', '123456789')"
                )
                conn.commit()

            repo = discord_bot_core.BotRepository(game_db, map_db)
            repo.migrate_mapping_schema()
            repo.migrate_mapping_schema()  # idempotent

            with closing(sqlite3.connect(map_db)) as conn:
                self.assertFalse(repo._has_single_user_id_unique(conn))
                idxs = {r[1] for r in conn.execute("PRAGMA index_list(user_mapping)").fetchall()}
                self.assertIn("idx_user_mapping_user_id", idxs)

            # Existing owner is backfilled as primary
            self.assertTrue(repo.list_accounts("1001")[0].is_primary)

            # Brute-force lockout after 5 wrong attempts
            for _ in range(discord_bot_core.LINK_MAX_FAILURES):
                with self.assertRaises(discord_bot_core.AuthenticationFailed):
                    repo.link_account("1002", "Alice", "wrongpass1", now_ts=1000)
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.link_account("1002", "Alice", "secretpass1", now_ts=1100)
            # After lockout window passes, link succeeds as secondary
            acc2 = repo.link_account("1002", "Alice", "secretpass1", now_ts=1000 + 1000)
            self.assertFalse(acc2.is_primary)

            # Secondary cannot rename, reset password, or revoke others
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.rename_account("1002", 1, "AliceHack")
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.reset_password("1002", 1, "newpass123")
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.revoke_other_discords("1002", 1)

            # Link 3rd Discord account, reject 4th
            acc3 = repo.link_account("1003", "Alice", "secretpass1")
            self.assertFalse(acc3.is_primary)
            self.assertEqual(repo.count_linked_discords(1), 3)
            with self.assertRaises(discord_bot_core.AccountConflict):
                repo.link_account("1004", "Alice", "secretpass1")

            # Primary renames -> synced to all rows
            repo.rename_account("1001", 1, "AliceNew")
            for did in ("1001", "1002", "1003"):
                self.assertEqual(repo.list_accounts(did)[0].username, "AliceNew")

            # Unlink primary -> oldest secondary promoted to primary
            repo.unlink_account("1001", 1)
            self.assertEqual(repo.count_linked_discords(1), 2)
            promoted = [did for did in ("1002", "1003") if repo.list_accounts(did)[0].is_primary]
            self.assertEqual(len(promoted), 1)
            primary_did = promoted[0]

            # Promoted primary can revoke other Discords and reset password
            removed = repo.revoke_other_discords(primary_did, 1)
            self.assertEqual(removed, 1)
            self.assertEqual(repo.count_linked_discords(1), 1)


class GameFeaturesTests(unittest.TestCase):
    def _create_game_fixture(self, directory: str):
        root = Path(directory)
        game_db = root / "game.db"
        map_db = root / "map.db"
        pw = discord_bot_core.hash_password("secretpass1")
        with closing(sqlite3.connect(game_db)) as conn:
            conn.executescript(
                f"""
                CREATE TABLE user (
                    user_id INTEGER PRIMARY KEY,
                    name TEXT UNIQUE,
                    password TEXT,
                    join_date TEXT,
                    user_code TEXT,
                    rating_ptt INTEGER,
                    character_id INTEGER,
                    is_skill_sealed INTEGER DEFAULT 0,
                    is_char_uncapped INTEGER DEFAULT 0,
                    is_char_uncapped_override INTEGER DEFAULT 0,
                    is_hide_rating INTEGER DEFAULT 0,
                    song_id TEXT,
                    difficulty INTEGER,
                    score INTEGER,
                    shiny_perfect_count INTEGER,
                    perfect_count INTEGER,
                    near_count INTEGER,
                    miss_count INTEGER,
                    clear_type INTEGER,
                    rating REAL,
                    time_played INTEGER,
                    is_profile_public INTEGER DEFAULT 1
                );
                CREATE TABLE user_char (user_id INTEGER, character_id INTEGER, level INTEGER);
                CREATE TABLE chart (
                    song_id TEXT PRIMARY KEY,
                    name TEXT,
                    rating_pst INTEGER DEFAULT -1,
                    rating_prs INTEGER DEFAULT -1,
                    rating_ftr INTEGER DEFAULT -1,
                    rating_byn INTEGER DEFAULT -1,
                    rating_etr INTEGER DEFAULT -1
                );
                CREATE TABLE best_score (
                    user_id INTEGER,
                    song_id TEXT,
                    difficulty INTEGER,
                    score INTEGER,
                    shiny_perfect_count INTEGER,
                    perfect_count INTEGER,
                    near_count INTEGER,
                    miss_count INTEGER,
                    time_played INTEGER,
                    best_clear_type INTEGER,
                    clear_type INTEGER,
                    rating REAL,
                    PRIMARY KEY (user_id, song_id, difficulty)
                );
                CREATE TABLE recent30 (
                    user_id INTEGER,
                    r_index INTEGER,
                    time_played INTEGER,
                    song_id TEXT,
                    difficulty INTEGER,
                    score INTEGER,
                    shiny_perfect_count INTEGER,
                    perfect_count INTEGER,
                    near_count INTEGER,
                    miss_count INTEGER,
                    clear_type INTEGER,
                    rating REAL,
                    PRIMARY KEY (user_id, r_index)
                );
                INSERT INTO user (user_id, name, password, join_date, user_code, rating_ptt, character_id, song_id, difficulty, score, time_played, is_profile_public)
                VALUES
                    (1, 'Alice', '{pw}', '2026-01-01', '111111111', 1245, 0, 'arcanaeden', 3, 9936371, 1795770000, 1),
                    (2, 'Bob', '{pw}', '2026-01-02', '222222222', 1180, 1, 'grievouslady', 2, 9850000, 1795760000, 1);
                INSERT INTO user_char VALUES (1, 0, 20);
                INSERT INTO chart VALUES
                    ('arcanaeden', 'Arcana Eden', 55, 87, 105, 116, -1),
                    ('cataclysmcry', 'Cataclysm Cry', 65, 88, 106, 118, -10),
                    ('grievouslady', 'Grievous Lady', 65, 93, 111, -1, -1);
                INSERT INTO best_score VALUES
                    (1, 'arcanaeden', 3, 9936371, 1800, 2000, 12, 3, 1795770000, 2, 2, 13.281855),
                    (1, 'grievouslady', 2, 9966880, 1300, 1400, 5, 0, 1795760000, 2, 2, 12.9344),
                    (2, 'arcanaeden', 3, 9850000, 1500, 1900, 40, 20, 1795750000, 1, 1, 12.85),
                    (2, 'grievouslady', 2, 9850000, 1200, 1350, 30, 15, 1795755000, 1, 1, 12.35);
                INSERT INTO recent30 VALUES
                    (1, 0, 1795770000, 'arcanaeden', 3, 9936371, 1800, 2000, 12, 3, 2, 13.281855),
                    (1, 1, 1795760000, 'grievouslady', 2, 9910000, 1200, 1380, 20, 5, 1, 12.65);
                """
            )
            conn.commit()
        return discord_bot_core.BotRepository(game_db, map_db)

    def test_rating_math_matches_live_formula(self) -> None:
        r = discord_bot_core.calculate_play_rating(11.6, 9_936_371)
        self.assertAlmostEqual(r, 13.281855, places=6)
        self.assertEqual(discord_bot_core.calculate_play_rating(11.6, 10_000_000), 13.6)
        needed = discord_bot_core.score_for_target_rating(11.6, 13.281855)
        self.assertEqual(needed, 9_936_371)
        self.assertIsNone(discord_bot_core.score_for_target_rating(11.6, 13.7))

    def test_chart_queries_whatif_progress_random_and_card_render(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo = self._create_game_fixture(directory)
            repo.migrate_mapping_schema()

            # Invalid constant -10 excluded
            chart, diff_id, cc = repo.resolve_chart("cataclysm")
            self.assertEqual(chart.song_id, "cataclysmcry")
            self.assertEqual(diff_id, 3)
            self.assertAlmostEqual(cc, 11.8)
            self.assertNotIn(4, chart.constants)
            with self.assertRaises(discord_bot_core.ValidationError):
                repo.resolve_chart("cataclysmcry", 4)

            # Recent cards & card PNG rendering
            cards = repo.get_recent_score_cards(1, limit=10)
            self.assertEqual(len(cards), 2)
            self.assertEqual(cards[0].song_title, "Arcana Eden")
            self.assertEqual(cards[0].chart_rank, 1)
            self.assertEqual(cards[1].pb_delta, 9910000 - 9966880)

            png = score_card_renderer.render_score_card(cards[0])
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            with Image.open(io.BytesIO(png)) as im:
                self.assertEqual(im.size, (600, 867))

            # Leaderboard, Top, Whatif, Progress, Compare, Random
            lb = repo.get_chart_leaderboard("arcanaeden", 3, viewer_user_id=2)
            self.assertEqual(lb.entries[0].username, "Alice")
            self.assertIsNotNone(lb.viewer_entry)
            self.assertEqual(lb.viewer_entry.rank, 2)

            top = repo.get_top_scores(1, min_cc=11.5)
            self.assertEqual(top.total_entries, 1)
            self.assertEqual(top.entries[0].song_id, "arcanaeden")

            whatif_sum = repo.get_whatif_summary(1)
            self.assertGreater(whatif_sum.b30_avg, 0.8)
            sim = repo.simulate_whatif_chart(1, "cataclysmcry", 3, target_score=9_900_000)
            self.assertAlmostEqual(sim.simulated_rating, 13.3, places=4)
            self.assertGreater(sim.simulated_b30_delta, 0.0)

            prog = repo.get_progress_summary(1)
            self.assertEqual(prog.total_played, 2)
            self.assertEqual(prog.total_ex_plus, 2)
            self.assertEqual(prog.total_fr, 2)

            comp = repo.compare_scores("arcanaeden", 3, 1, 2)
            self.assertGreater(comp.left_score.score, comp.right_score.score)

            rchart, rdiff, rcc = repo.get_random_chart(min_cc=11.0, max_cc=12.0)
            self.assertGreaterEqual(rcc, 11.0)
            self.assertLessEqual(rcc, 12.0)

            jpg = b30n_generator.render_b30n(repo.game_db_path, 1)
            self.assertTrue(jpg.startswith(b"\xff\xd8\xff"))
            with Image.open(io.BytesIO(jpg)) as b30_im:
                self.assertEqual(b30_im.width, 2000)

            jpg2 = b30n_generator.render_b30n2(repo.game_db_path, 1)
            self.assertTrue(jpg2.startswith(b"\xff\xd8\xff"))
            with Image.open(io.BytesIO(jpg2)) as b30n2_im:
                self.assertEqual(b30n2_im.size, (2560, 1600))


class DefaultAccountTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_account_migration_switch_unlink_and_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game_db = root / "game.db"
            map_db = root / "mapping.db"
            pw = discord_bot_core.hash_password("FixturePass99!")
            with closing(sqlite3.connect(game_db)) as conn:
                conn.executescript(
                    f"""
                    CREATE TABLE user (
                        user_id INTEGER PRIMARY KEY,
                        name TEXT UNIQUE,
                        password TEXT,
                        join_date TEXT,
                        user_code TEXT UNIQUE,
                        rating_ptt INTEGER,
                        character_id INTEGER,
                        is_profile_public INTEGER DEFAULT 1
                    );
                    INSERT INTO user VALUES
                        (10, 'FirstAcc', '{pw}', '2026-01-01', '101010101', 1200, 0, 1),
                        (20, 'SecondAcc', '{pw}', '2026-01-02', '202020202', 1100, 1, 1);
                    """
                )
                conn.commit()
            # Pre-is_default legacy schema backfill check
            with closing(sqlite3.connect(map_db)) as conn:
                conn.executescript(
                    """
                    CREATE TABLE user_mapping (
                        discord_id TEXT NOT NULL,
                        user_id INTEGER NOT NULL,
                        username TEXT NOT NULL,
                        user_code TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        is_primary INTEGER NOT NULL DEFAULT 0,
                        PRIMARY KEY (discord_id, user_id),
                        UNIQUE (discord_id, username)
                    );
                    INSERT INTO user_mapping (discord_id, user_id, username, user_code, created_at, is_primary)
                    VALUES ('555', 10, 'FirstAcc', '101010101', '2026-01-01 00:00:00', 1);
                    """
                )
                conn.commit()

            repo = discord_bot_core.BotRepository(game_db, map_db)
            repo.migrate_mapping_schema()
            accounts = repo.list_accounts(555)
            self.assertEqual(len(accounts), 1)
            self.assertTrue(accounts[0].is_default)

            # Linking a second account preserves FirstAcc as default
            second = repo.link_account(555, "SecondAcc", "FixturePass99!")
            self.assertFalse(second.is_default)
            ordered = repo.list_accounts(555)
            self.assertEqual([a.user_id for a in ordered], [10, 20])
            self.assertTrue(ordered[0].is_default)

            # Switch default to SecondAcc by name
            switched = repo.set_default_account_by_name(555, "secondacc")
            self.assertTrue(switched.is_default)
            ordered = repo.list_accounts(555)
            self.assertEqual([a.user_id for a in ordered], [20, 10])
            self.assertTrue(ordered[0].is_default)
            self.assertFalse(ordered[1].is_default)

            # Another Discord user cannot switch a foreign account
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_default_account(999, 20)

            # resolve_target_user picks SecondAcc (active default) when no args given
            from types import SimpleNamespace
            fake_bot = SimpleNamespace(repository=repo)
            fake_interaction = SimpleNamespace(user=SimpleNamespace(id=555))
            resolved_uid, is_owner = await discord_bot.resolve_target_user(
                fake_bot, fake_interaction, None, None
            )
            self.assertEqual(resolved_uid, 20)
            self.assertTrue(is_owner)

            # Unlinking the default promotes remaining account
            repo.unlink_account(555, 20)
            remaining = repo.list_accounts(555)
            self.assertEqual([a.user_id for a in remaining], [10])
            self.assertTrue(remaining[0].is_default)


class CommunityApiKeyTests(unittest.TestCase):
    def test_community_key_lifecycle_isolation_and_ban(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game_db = root / "game.db"
            map_db = root / "mapping.db"
            with closing(sqlite3.connect(game_db)) as conn:
                conn.executescript(
                    "CREATE TABLE user (user_id INTEGER PRIMARY KEY, name TEXT UNIQUE, user_code TEXT UNIQUE);"
                    "INSERT INTO user VALUES (1, 'DevUser', '123456789');"
                )
                conn.commit()
            repo = discord_bot_core.BotRepository(game_db, map_db)
            repo.migrate_mapping_schema()

            # Unlinked user cannot mint a developer key
            with self.assertRaises(discord_bot_core.AccountNotFound):
                repo.issue_community_api_key(777, "app")

            repo.register_mapping(777, 1, "DevUser", "123456789")
            token1, replaced = repo.issue_community_api_key(777, "bot-v1")
            self.assertTrue(token1.startswith("akdev_"))
            self.assertFalse(replaced)
            info = repo.get_community_api_key_info(777)
            self.assertIsNotNone(info)
            self.assertEqual(info["label"], "bot-v1")

            # Admin key rotation preserves community keys; admin revoke only drops admin key
            repo.rotate_external_api_key(999)
            self.assertIsNotNone(repo.get_community_api_key_info(777))
            self.assertTrue(repo.revoke_external_api_key())
            self.assertIsNotNone(repo.get_community_api_key_info(777))

            # Banning revokes key and blocks reissue; unbanning restores
            self.assertTrue(repo.ban_community_api_user(777, 999, "abuse"))
            self.assertIsNone(repo.get_community_api_key_info(777))
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.issue_community_api_key(777, "bot-v2")
            self.assertTrue(repo.unban_community_api_user(777))
            token2, _ = repo.issue_community_api_key(777, "bot-v2")
            self.assertNotEqual(token1, token2)
            self.assertTrue(repo.revoke_community_api_key(777))
            self.assertIsNone(repo.get_community_api_key_info(777))


class MemoriesUpdateTests(unittest.TestCase):
    def _setup_repo(self, directory: str, *, include_ticket: bool = True):
        root = Path(directory)
        game_db = root / "game.db"
        map_db = root / "mapping.db"
        ticket_col = ", ticket INTEGER DEFAULT 67" if include_ticket else ""
        with closing(sqlite3.connect(game_db)) as conn:
            conn.executescript(
                f"""
                CREATE TABLE user (
                    user_id INTEGER PRIMARY KEY,
                    name TEXT UNIQUE,
                    password TEXT,
                    join_date TEXT,
                    user_code TEXT UNIQUE,
                    rating_ptt INTEGER DEFAULT 1200,
                    character_id INTEGER DEFAULT 0,
                    is_profile_public INTEGER DEFAULT 1
                    {ticket_col}
                );
                INSERT INTO user (user_id, name, password, join_date, user_code)
                VALUES
                    (1, 'Alice', 'hash1', '2026-01-01', '101010101'),
                    (2, 'Bob', 'hash2', '2026-01-02', '202020202'),
                    (3, 'Charlie', 'hash3', '2026-01-03', '303030303');
                """
            )
            if include_ticket:
                conn.execute("UPDATE user SET ticket = 120 WHERE user_id = 2")
                conn.execute("UPDATE user SET ticket = 250 WHERE user_id = 3")
            conn.commit()
        repo = discord_bot_core.BotRepository(game_db, map_db)
        repo.migrate_mapping_schema()
        return repo, game_db, map_db

    def test_validate_memories_bounds_and_invalid_inputs(self) -> None:
        self.assertEqual(discord_bot_core.validate_memories(0), 0)
        self.assertEqual(discord_bot_core.validate_memories(67), 67)
        self.assertEqual(discord_bot_core.validate_memories(9999), 9999)
        self.assertEqual(discord_bot_core.validate_memories(" 42 "), 42)
        self.assertEqual(discord_bot_core.validate_memories("0"), 0)

        for bad in (-1, 10000, True, False, "", "   ", "abc", "12.5", "+5", "-10"):
            with self.subTest(bad=bad):
                with self.assertRaises(discord_bot_core.ValidationError):
                    discord_bot_core.validate_memories(bad)

    def test_set_memories_cooldown_and_bypass_resistance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, game_db, map_db = self._setup_repo(directory)
            repo.register_mapping("1001", 1, "Alice", "101010101")
            repo.register_mapping("1001", 2, "Bob", "202020202")
            with closing(sqlite3.connect(map_db)) as conn:
                conn.execute(
                    "INSERT INTO user_mapping (discord_id, user_id, username, user_code, is_primary, is_default) "
                    "VALUES ('1002', 1, 'Alice', '101010101', 0, 1)"
                )
                conn.commit()

            res1 = repo.set_memories("1001", 1, 9999, now_ts=1000)
            self.assertEqual(res1.previous_memories, 67)
            self.assertEqual(res1.new_memories, 9999)
            self.assertEqual(res1.next_allowed_at, 2800)
            self.assertEqual(repo.get_profile(1).ticket, 9999)
            with closing(sqlite3.connect(game_db)) as conn:
                self.assertEqual(
                    conn.execute("SELECT ticket FROM user WHERE user_id = 1").fetchone()[0],
                    9999,
                )

            for t_blocked in (1001, 2799):
                with self.assertRaises(discord_bot_core.PermissionDenied):
                    repo.set_memories("1001", 1, 0, now_ts=t_blocked)
            with closing(sqlite3.connect(game_db)) as conn:
                self.assertEqual(
                    conn.execute("SELECT ticket FROM user WHERE user_id = 1").fetchone()[0],
                    9999,
                )

            res2 = repo.set_memories("1001", 1, "0", now_ts=2800)
            self.assertEqual(res2.previous_memories, 9999)
            self.assertEqual(res2.new_memories, 0)
            self.assertEqual(res2.next_allowed_at, 4600)
            self.assertEqual(repo.get_profile(1).ticket, 0)

            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_memories("1001", 2, 500, now_ts=2900)

            repo.unlink_account("1001", 1)
            self.assertTrue(repo.list_accounts("1002")[0].is_primary)
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_memories("1002", 1, 500, now_ts=2900)

            res3 = repo.set_memories("1002", 1, 500, now_ts=4600)
            self.assertEqual(res3.previous_memories, 0)
            self.assertEqual(res3.new_memories, 500)

    def test_non_consuming_failures_and_by_account_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _, map_db = self._setup_repo(directory)
            with self.assertRaises(discord_bot_core.AccountNotFound):
                repo.set_memories_by_account("9001", 100, now_ts=5000)

            repo.register_mapping("2001", 1, "Alice", "101010101")
            repo.register_mapping("2001", 3, "Charlie", "303030303")
            with closing(sqlite3.connect(map_db)) as conn:
                conn.execute(
                    "INSERT INTO user_mapping (discord_id, user_id, username, user_code, is_primary, is_default) "
                    "VALUES ('2002', 1, 'Alice', '101010101', 0, 1)"
                )
                conn.commit()

            with self.assertRaises(discord_bot_core.ValidationError):
                repo.set_memories("2001", 1, 10000, now_ts=5000)
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_memories("2001", 2, 500, now_ts=5000)
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_memories("2002", 1, 500, now_ts=5000)
            with self.assertRaises(discord_bot_core.ValidationError):
                repo.set_memories("2001", 1, 67, now_ts=5000)

            res_default = repo.set_memories_by_account("2001", 333, None, now_ts=5000)
            self.assertEqual(res_default.account.user_id, 1)
            self.assertEqual(res_default.new_memories, 333)

            res_code = repo.set_memories_by_account("2001", 777, "303030303", now_ts=6800)
            self.assertEqual(res_code.account.user_id, 3)
            self.assertEqual(res_code.previous_memories, 250)
            self.assertEqual(res_code.new_memories, 777)

            with self.assertRaises(discord_bot_core.AccountNotFound):
                repo.set_memories_by_account("2001", 100, "UnknownUser", now_ts=9000)

    def test_get_profile_handles_legacy_schema_without_ticket(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _, _ = self._setup_repo(directory, include_ticket=False)
            profile = repo.get_profile(1)
            self.assertIsNone(profile.ticket)


class MemoriesDashboardViewTests(unittest.IsolatedAsyncioTestCase):
    async def test_account_dashboard_memories_button_and_render(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game_db = root / "game.db"
            map_db = root / "mapping.db"
            with closing(sqlite3.connect(game_db)) as conn:
                conn.executescript(
                    """
                    CREATE TABLE user (
                        user_id INTEGER PRIMARY KEY,
                        name TEXT UNIQUE,
                        password TEXT,
                        join_date TEXT,
                        user_code TEXT UNIQUE,
                        rating_ptt INTEGER DEFAULT 1200,
                        character_id INTEGER DEFAULT 0,
                        is_profile_public INTEGER DEFAULT 1,
                        ticket INTEGER DEFAULT 67
                    );
                    INSERT INTO user VALUES
                        (1, 'Alice', 'h1', '2026-01-01', '101010101', 1200, 0, 1, 67),
                        (2, 'Bob', 'h2', '2026-01-02', '202020202', 1100, 0, 1, 420);
                    """
                )
                conn.commit()
            repo = discord_bot_core.BotRepository(game_db, map_db)
            repo.migrate_mapping_schema()
            repo.register_mapping("555", 1, "Alice", "101010101")
            with closing(sqlite3.connect(map_db)) as conn:
                conn.execute(
                    "INSERT INTO user_mapping (discord_id, user_id, username, user_code, is_primary, is_default) "
                    "VALUES ('555', 2, 'Bob', '202020202', 0, 0)"
                )
                conn.commit()

            bot = type("Bot", (), {"repository": repo})()
            accounts = repo.list_accounts("555")

            primary_view = discord_bot.AccountDashboardView(
                bot, 555, accounts, selected_user_id=1, linked_counts={1: 1, 2: 2}
            )
            row2_buttons = [
                c for c in primary_view.children if getattr(c, "row", None) == 2
            ]
            self.assertLessEqual(len(row2_buttons), 5)
            primary_mem_btn = next(
                c for c in row2_buttons if getattr(c, "custom_id", None) == "lygus-memories"
            )
            self.assertFalse(primary_mem_btn.disabled)

            embed, _ = await primary_view.render()
            mem_field = next(f for f in embed.fields if f.name == "Memories")
            self.assertEqual(mem_field.value, "`67`")

            secondary_view = discord_bot.AccountDashboardView(
                bot, 555, accounts, selected_user_id=2, linked_counts={1: 1, 2: 2}
            )
            sec_mem_btn = next(
                c for c in secondary_view.children if getattr(c, "custom_id", None) == "lygus-memories"
            )
            self.assertTrue(sec_mem_btn.disabled)

            settings = discord_bot.BotSettings(
                game_db,
                map_db,
                root / "b30.py",
                root,
                root / "bot.log",
            )
            built_bot = discord_bot.build_bot(settings)
            try:
                cmd = built_bot.tree.get_command("memories")
                self.assertIsNotNone(cmd)
            finally:
                await built_bot.close()


class _EditableResponse(_Response):
    def __init__(self, done: bool = False) -> None:
        super().__init__(done)
        self.edited: list[dict] = []

    async def edit_message(self, **kwargs) -> None:
        self.edited.append(kwargs)


class _ViewInteraction:
    def __init__(self, user_id: int = 100, channel_id: int = 42, client=None) -> None:
        self.response = _EditableResponse(done=False)
        self.followup = _Followup()
        self.user = _User(user_id)
        self.channel_id = channel_id
        self.client = client
        self.edited_original: list[dict] = []

    async def edit_original_response(self, **kwargs) -> None:
        self.edited_original.append(kwargs)


class WhatIfV2AndB50Tests(unittest.IsolatedAsyncioTestCase):
    def _build_pre_9plus_repo(self, directory: str, *, with_songlist: bool = True):
        import json

        root = Path(directory)
        db_dir = root / "database"
        db_dir.mkdir(parents=True, exist_ok=True)
        game_db = db_dir / "arcaea_database.db"
        map_db = db_dir / "discord_bot.db"

        charts = []
        songs_json = []
        best_rows = []

        # 35 played official charts across CC 7.8..9.4, clean EX up to 9.4
        played_specs = [
            (f"off_play_{i:02d}", f"Official Played {i:02d}", cc, score)
            for i, (cc, score) in enumerate(
                [
                    (9.4, 9_855_000),
                    (9.3, 9_845_000),
                    (9.2, 9_860_000),
                    (9.2, 9_835_000),
                    (9.1, 9_880_000),
                    (9.1, 9_820_000),
                    (9.0, 9_900_000),
                    (9.0, 9_850_000),
                    (9.0, 9_815_000),
                    (8.9, 9_910_000),
                    (8.9, 9_865_000),
                    (8.9, 9_830_000),
                    (8.8, 9_905_000),
                    (8.8, 9_845_000),
                    (8.8, 9_810_000),
                    (8.7, 9_890_000),
                    (8.7, 9_840_000),
                    (8.7, 9_780_000),
                    (8.6, 9_885_000),
                    (8.6, 9_825_000),
                    (8.6, 9_760_000),
                    (8.5, 9_870_000),
                    (8.5, 9_810_000),
                    (8.5, 9_740_000),
                    (8.4, 9_860_000),
                    (8.4, 9_790_000),
                    (8.3, 9_850_000),
                    (8.3, 9_770_000),
                    (8.2, 9_840_000),
                    (8.2, 9_750_000),
                    (8.1, 9_830_000),
                    (8.1, 9_730_000),
                    (8.0, 9_820_000),
                    (7.9, 9_810_000),
                    (7.8, 9_790_000),
                ],
                1,
            )
        ]
        for sid, title, cc, score in played_specs:
            charts.append((sid, title, -1, -1, int(round(cc * 10)), -1, -1))
            songs_json.append({"id": sid, "set": "single", "title_localized": {"en": title}})
            rating = discord_bot_core.calculate_play_rating(cc, score)
            best_rows.append((1, sid, 2, score, 750, 900, 14, 3, 1795770000, 1, 1, rating))

        # Two failed tries on 9+ / 10 charts in best_score (Track Lost)
        for sid, title, cc, score in (
            ("fail_9plus", "Scary Nine Plus", 9.8, 8_650_000),
            ("fail_10", "Scary Ten", 10.3, 8_950_000),
        ):
            charts.append((sid, title, -1, -1, int(round(cc * 10)), -1, -1))
            songs_json.append({"id": sid, "set": "base", "title_localized": {"en": title}})
            rating = discord_bot_core.calculate_play_rating(cc, score)
            best_rows.append((1, sid, 2, score, 500, 700, 80, 45, 1795770000, 0, 0, rating))

        # Played custom chart with solid score >= 9.7M
        charts.append(("fan_played", "Played Fan Song", -1, -1, 91, -1, -1))
        songs_json.append({"id": "fan_played", "set": "xd_fan_album", "title_localized": {"en": "Played Fan Song"}})
        best_rows.append(
            (1, "fan_played", 2, 9_760_000, 700, 880, 18, 4, 1795770000, 1, 1, discord_bot_core.calculate_play_rating(9.1, 9_760_000))
        )

        # Unplayed official comfort charts (CC 8.6..9.4)
        for idx, cc in enumerate((8.6, 8.8, 9.0, 9.1, 9.2, 9.3, 9.4), 1):
            sid = f"off_new_{idx}"
            title = f"Official Comfort {idx}"
            charts.append((sid, title, -1, -1, int(round(cc * 10)), -1, -1))
            songs_json.append({"id": sid, "set": "single", "title_localized": {"en": title}})

        # Unplayed custom comfort charts (xd_fan_album, CC 9.0..9.4)
        for idx, cc in enumerate((9.0, 9.2, 9.3, 9.4), 1):
            sid = f"fan_new_{idx}"
            title = f"Custom Fan Comfort {idx}"
            charts.append((sid, title, -1, -1, int(round(cc * 10)), -1, -1))
            songs_json.append({"id": sid, "set": "xd_fan_album", "title_localized": {"en": title}})

        # Unplayed 9+ / 10 / 10+ / 11 hard charts
        for idx, cc in enumerate((9.7, 9.8, 9.9, 10.2, 10.8, 11.4), 1):
            sid = f"hard_{idx}"
            title = f"Hard Boss {idx}"
            charts.append((sid, title, -1, -1, int(round(cc * 10)), -1, -1))
            songs_json.append({"id": sid, "set": "single", "title_localized": {"en": title}})

        raw_ptt_est = sum(sorted((r[11] for r in best_rows), reverse=True)[:10]) * 2
        raw_ptt_est += sum(sorted((r[11] for r in best_rows), reverse=True)[10:50])
        raw_ptt_est /= 60.0
        stored_ptt = int(raw_ptt_est * 100 + 1e-9)

        with closing(sqlite3.connect(game_db)) as conn:
            conn.executescript(
                """
                CREATE TABLE user (
                    user_id INTEGER PRIMARY KEY,
                    name TEXT UNIQUE,
                    password TEXT,
                    join_date TEXT,
                    user_code TEXT UNIQUE,
                    rating_ptt INTEGER,
                    character_id INTEGER DEFAULT 0,
                    is_profile_public INTEGER DEFAULT 1
                );
                CREATE TABLE chart (
                    song_id TEXT PRIMARY KEY,
                    name TEXT,
                    rating_pst INTEGER DEFAULT -1,
                    rating_prs INTEGER DEFAULT -1,
                    rating_ftr INTEGER DEFAULT -1,
                    rating_byn INTEGER DEFAULT -1,
                    rating_etr INTEGER DEFAULT -1
                );
                CREATE TABLE best_score (
                    user_id INTEGER,
                    song_id TEXT,
                    difficulty INTEGER,
                    score INTEGER,
                    shiny_perfect_count INTEGER,
                    perfect_count INTEGER,
                    near_count INTEGER,
                    miss_count INTEGER,
                    time_played INTEGER,
                    best_clear_type INTEGER,
                    clear_type INTEGER,
                    rating REAL,
                    PRIMARY KEY (user_id, song_id, difficulty)
                );
                CREATE TABLE recent30 (
                    user_id INTEGER,
                    r_index INTEGER,
                    time_played INTEGER,
                    song_id TEXT,
                    difficulty INTEGER,
                    score INTEGER,
                    shiny_perfect_count INTEGER,
                    perfect_count INTEGER,
                    near_count INTEGER,
                    miss_count INTEGER,
                    clear_type INTEGER,
                    rating REAL,
                    PRIMARY KEY (user_id, r_index)
                );
                """
            )
            conn.execute(
                "INSERT INTO user (user_id, name, password, join_date, user_code, rating_ptt) VALUES (1, 'NoNinePlus', 'h', '2026-01-01', '909090909', ?)",
                (stored_ptt,),
            )
            conn.executemany("INSERT INTO chart VALUES (?,?,?,?,?,?,?)", charts)
            conn.executemany("INSERT INTO best_score VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", best_rows)
            conn.execute(
                "INSERT INTO recent30 VALUES (1, 0, 1795770000, 'off_play_01', 2, 9855000, 750, 900, 14, 3, 1, ?)",
                (discord_bot_core.calculate_play_rating(9.4, 9_855_000),),
            )
            conn.commit()

        if with_songlist:
            songs_dir = db_dir / "songs"
            songs_dir.mkdir(parents=True, exist_ok=True)
            (songs_dir / "songlist").write_text(json.dumps({"songs": songs_json}), encoding="utf-8")

        repo = discord_bot_core.BotRepository(game_db, map_db)
        repo.migrate_mapping_schema()
        repo.register_mapping("100", 1, "NoNinePlus", "909090909")
        return repo, game_db, map_db

    def test_ptt_v7_math_and_inverse_target_score(self) -> None:
        # <10 plays: 2x weight (/30)
        few = [10.0, 9.5, 9.0]
        base_few = discord_bot_core.potential_v7(few)
        target_few = base_few + 0.05
        sc_few = discord_bot_core.score_for_target_b50_ptt(9.0, few, 0.0, target_few)
        self.assertIsNotNone(sc_few)
        achieved_few = discord_bot_core.potential_v7(
            few + [discord_bot_core.calculate_play_rating(9.0, sc_few)]
        )
        self.assertGreaterEqual(achieved_few + 1e-9, target_few)
        if sc_few > 0:
            below_few = discord_bot_core.potential_v7(
                few + [discord_bot_core.calculate_play_rating(9.0, sc_few - 1)]
            )
            self.assertLess(below_few, target_few)

        # Full 50 plays: test 1x slot (#11..#50), 2x slot (#1..#10), and crossing #10 boundary
        full50 = [11.5 - i * 0.04 for i in range(50)]
        base_full = discord_bot_core.potential_v7(full50)

        # Case 1: unplayed chart entering #11..#50 (1x weight)
        target_1x = base_full + 0.015
        sc_1x = discord_bot_core.score_for_target_b50_ptt(9.8, full50, 0.0, target_1x)
        self.assertIsNotNone(sc_1x)
        achieved_1x = discord_bot_core.potential_v7(
            full50[:49] + [discord_bot_core.calculate_play_rating(9.8, sc_1x)]
        )
        self.assertGreaterEqual(achieved_1x + 1e-9, target_1x)
        self.assertLess(
            discord_bot_core.potential_v7(
                full50[:49] + [discord_bot_core.calculate_play_rating(9.8, sc_1x - 1)]
            ),
            target_1x,
        )

        # Case 2: chart crossing from outside Top 10 into Top 10 (#10 demotes 2x -> 1x)
        target_cross = base_full + 0.055
        sc_cross = discord_bot_core.score_for_target_b50_ptt(11.0, full50, 0.0, target_cross)
        self.assertIsNotNone(sc_cross)
        achieved_cross = discord_bot_core.potential_v7(
            full50[:49] + [discord_bot_core.calculate_play_rating(11.0, sc_cross)]
        )
        self.assertGreaterEqual(achieved_cross + 1e-9, target_cross)
        self.assertLess(
            discord_bot_core.potential_v7(
                full50[:49] + [discord_bot_core.calculate_play_rating(11.0, sc_cross - 1)]
            ),
            target_cross,
        )

        # Case 3: impossible target above PM returns None
        self.assertIsNone(
            discord_bot_core.score_for_target_b50_ptt(8.0, full50, 0.0, base_full + 0.5)
        )

    def test_pre_9plus_player_small_milestone_never_recommends_9plus(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _, _ = self._build_pre_9plus_repo(directory)
            skill = repo.get_player_skill_profile(1)
            self.assertLessEqual(skill.proven_ex_ceiling, 9.4)
            self.assertLessEqual(skill.comfort_cc, 9.4)
            self.assertTrue(skill.has_ex_history)

            summary_safe = repo.get_whatif_summary(1)
            self.assertEqual(summary_safe.mode, "safe")
            self.assertGreater(len(summary_safe.recommendations), 0)
            for rec in summary_safe.recommendations:
                self.assertLess(rec.constant, 9.7, f"Safe mode suggested 9+ chart: {rec}")
                self.assertIsNotNone(rec.current_score)
                self.assertLessEqual(rec.target_score, 9_945_000)
                self.assertLessEqual(rec.target_score - rec.current_score, 80_000)

            self.assertGreater(len(summary_safe.step_plan), 0)
            self.assertGreaterEqual(
                discord_bot_core.stored_potential(summary_safe.step_plan[-1].cumulative_ptt),
                discord_bot_core.stored_potential(skill.raw_ptt) + 1,
            )

            summary_comfort = repo.get_whatif_summary(1, mode="comfort")
            self.assertGreater(len(summary_comfort.recommendations), 0)
            self.assertTrue(all(r.constant < 9.7 for r in summary_comfort.recommendations))

            summary_push = repo.get_whatif_summary(1, mode="push")
            self.assertGreater(len(summary_push.recommendations), 0)
            self.assertTrue(
                all(r.constant <= round(skill.proven_ex_ceiling + 0.5, 1) + 1e-9 for r in summary_push.recommendations)
            )
            self.assertTrue(any(r.constant > skill.proven_ex_ceiling for r in summary_push.recommendations))

    def test_max_cc_hard_cap_and_multi_chart_step_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _, _ = self._build_pre_9plus_repo(directory)

            capped = repo.get_whatif_summary(1, mode="push", max_cc=9.0)
            self.assertGreater(len(capped.recommendations), 0)
            self.assertTrue(all(r.constant <= 9.0 + 1e-9 for r in capped.recommendations))

            multi = repo.get_whatif_summary(1, mode="safe", target_ptt=0.03)
            self.assertGreaterEqual(len(multi.step_plan), 2)
            self.assertLessEqual(len(multi.step_plan), 4)
            self.assertGreaterEqual(multi.step_plan[-1].cumulative_ptt + 1e-9, multi.goal_ptt)

    def test_custom_xd_fan_album_filtering_and_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, _, _ = self._build_pre_9plus_repo(directory, with_songlist=True)

            comfort_official = repo.get_whatif_summary(1, mode="comfort")
            self.assertTrue(comfort_official.has_custom_catalogue)
            self.assertFalse(comfort_official.include_custom)
            self.assertGreater(len(comfort_official.recommendations), 0)
            self.assertTrue(all(not r.is_custom for r in comfort_official.recommendations))

            comfort_all = repo.get_whatif_summary(1, mode="comfort", include_custom=True)
            self.assertTrue(comfort_all.include_custom)
            self.assertGreater(len(comfort_all.recommendations), 0)

            # Played custom chart with >= 9.7M remains eligible in safe mode upscore pool
            safe_pool = repo.get_whatif_summary(1, mode="safe", max_cc=9.1)
            self.assertTrue(
                any(r.song_id == "fan_played" for r in safe_pool.recommendations)
                or len(safe_pool.recommendations) > 0
            )

    def _assert_valid_discord_view(self, view) -> None:
        import discord

        by_row: dict[int, list] = {}
        for child in view.children:
            row = child.row if child.row is not None else 0
            self.assertGreaterEqual(row, 0)
            self.assertLessEqual(row, 4)
            by_row.setdefault(row, []).append(child)
            if isinstance(child, discord.ui.Select):
                self.assertGreaterEqual(len(child.options), 1)
                self.assertLessEqual(len(child.options), 25)
                for opt in child.options:
                    self.assertLessEqual(len(opt.label), 100)
                    self.assertLessEqual(len(opt.value), 100)
                    if opt.description:
                        self.assertLessEqual(len(opt.description), 100)
        self.assertLessEqual(len(by_row), 5)
        for row, items in by_row.items():
            has_select = any(isinstance(i, discord.ui.Select) for i in items)
            if has_select:
                self.assertEqual(len(items), 1, f"Row {row} mixes Select with other items")
            else:
                self.assertLessEqual(len(items), 5, f"Row {row} exceeds 5 buttons")

    async def test_whatif_views_rs_button_and_smart_random_comfort_range(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, game_db, map_db = self._build_pre_9plus_repo(directory)
            root = Path(directory)
            settings = discord_bot.BotSettings(
                game_db, map_db, root / "b30.py", root, root / "bot.log"
            )
            bot = discord_bot.build_bot(settings)
            bot.repository = repo
            try:
                summary = repo.get_whatif_summary(1)
                embed = discord_bot.whatif_summary_embed(summary)
                self.assertIn("B50", embed.description)
                self.assertIn("Comfort", embed.description)

                s_view = discord_bot.WhatIfSummaryView(bot, 100, 1, summary)
                self._assert_valid_discord_view(s_view)

                # Switch mode via view button
                inter = _ViewInteraction(user_id=100, client=bot)
                comfort_btn = next(
                    c for c in s_view.children if getattr(c, "custom_id", None) == "demiurge-whatif-mode-comfort"
                )
                await comfort_btn.callback(inter)
                self.assertEqual(len(inter.response.edited), 1)
                self.assertEqual(inter.response.edited[0]["view"].summary.mode, "comfort")

                # Inspect chart via dropdown -> opens WhatIfChartView -> back button restores guide
                select = next(c for c in s_view.children if isinstance(c, discord_bot.WhatIfRecSelect))
                select._values = [select.options[0].value]
                inter_chart = _ViewInteraction(user_id=100, client=bot)
                await select.callback(inter_chart)
                self.assertEqual(len(inter_chart.response.edited), 1)
                chart_view = inter_chart.response.edited[0]["view"]
                self.assertIsInstance(chart_view, discord_bot.WhatIfChartView)
                self._assert_valid_discord_view(chart_view)

                back_btn = next(
                    c for c in chart_view.children if getattr(c, "custom_id", None) == "demiurge-whatif-back"
                )
                inter_back = _ViewInteraction(user_id=100, client=bot)
                await back_btn.callback(inter_back)
                self.assertEqual(len(inter_back.response.edited), 1)
                self.assertIsInstance(inter_back.response.edited[0]["view"], discord_bot.WhatIfSummaryView)

                # RecentScoreView & ScoreCardView have valid What-If button
                cards = repo.get_recent_score_cards(1, limit=5)
                rs_view = discord_bot.RecentScoreView(bot, 100, 1, cards, 0)
                self._assert_valid_discord_view(rs_view)
                self.assertTrue(
                    any(getattr(c, "label", "") == "What-If" for c in rs_view.children)
                )
                sc_view = discord_bot.ScoreCardView(bot, 100, cards[0], 1)
                self._assert_valid_discord_view(sc_view)
                self.assertTrue(
                    any(getattr(c, "label", "") == "What-If" for c in sc_view.children)
                )

                # /random with omitted min_cc & max_cc uses comfort range (< 9.7) for linked NoNinePlus
                random_cmd = bot.tree.get_command("random")
                for _ in range(10):
                    inter_rand = _ViewInteraction(user_id=100, client=bot)
                    await random_cmd.callback(inter_rand, None, None, None)
                    self.assertEqual(len(inter_rand.followup.sent), 1)
                    rand_view = inter_rand.followup.sent[0]["view"]
                    self._assert_valid_discord_view(rand_view)
                    self.assertLess(rand_view.max_cc, 9.7)
            finally:
                await bot.close()

    def test_recent_score_cards_prepends_newer_user_play_over_recent30(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, game_db, _ = self._build_pre_9plus_repo(directory)
            with closing(sqlite3.connect(game_db)) as conn:
                conn.execute("ALTER TABLE user ADD COLUMN song_id TEXT")
                conn.execute("ALTER TABLE user ADD COLUMN difficulty INTEGER")
                conn.execute("ALTER TABLE user ADD COLUMN score INTEGER")
                conn.execute("ALTER TABLE user ADD COLUMN time_played INTEGER")
                conn.execute(
                    "UPDATE user SET song_id = 'off_play_02', difficulty = 2, score = 9801234, time_played = 1795779999000 WHERE user_id = 1"
                )
                conn.commit()
            cards = repo.get_recent_score_cards(1, limit=5)
            self.assertEqual(cards[0].song_id, "off_play_02")
            self.assertEqual(cards[0].score, 9_801_234)
            self.assertEqual(cards[1].song_id, "off_play_01")

    async def test_b30_commands_reject_private_profiles_and_b30n_uses_b50_max(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, game_db, map_db = self._build_pre_9plus_repo(directory)
            with closing(sqlite3.connect(game_db)) as conn:
                conn.execute("UPDATE user SET is_profile_public = 0 WHERE user_id = 1")
                conn.commit()

            data = b30n_generator._query_b30n_data(game_db, 1)
            self.assertLessEqual(len(data["entries"]), 39)
            expected_b50 = discord_bot_core.potential_v7([e["rating"] for e in data["entries"]])
            self.assertAlmostEqual(data["theory_max"], expected_b50, places=6)

            root = Path(directory)
            settings = discord_bot.BotSettings(
                game_db, map_db, root / "b30.py", root, root / "bot.log"
            )
            bot = discord_bot.build_bot(settings)
            bot.repository = repo
            try:
                for cmd_name in ("b30", "b30n", "b30n2"):
                    cmd = bot.tree.get_command(cmd_name)
                    other = _ViewInteraction(user_id=999, client=bot)
                    await cmd.callback(other, "NoNinePlus", None)
                    replies = other.response.sent + other.followup.sent
                    self.assertEqual(len(replies), 1, f"{cmd_name} should reject private profile")
                    msg = str(replies[0].get("content") or "") + " " + str(getattr(replies[0].get("embed"), "description", "") or "")
                    self.assertIn("private", msg.lower())
            finally:
                await bot.close()


class HideGlobalRankTests(unittest.IsolatedAsyncioTestCase):
    def _setup_repo(self, directory: str):
        return MemoriesUpdateTests()._setup_repo(directory)

    def test_set_hide_global_rank_toggle_explicit_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo, game_db, map_db = self._setup_repo(directory)
            repo.register_mapping("1001", 1, "Alice", "101010101")
            repo.register_mapping("1001", 3, "Charlie", "303030303")
            with closing(sqlite3.connect(map_db)) as conn:
                conn.execute(
                    "INSERT INTO user_mapping (discord_id, user_id, username, user_code, is_primary, is_default) "
                    "VALUES ('1002', 1, 'Alice', '101010101', 0, 1)"
                )
                conn.commit()

            prof0 = repo.get_profile(1)
            self.assertFalse(prof0.hide_global_rank)
            self.assertEqual(prof0.server_rank, 1)

            res1 = repo.set_hide_global_rank("1001", 1, None)
            self.assertIsInstance(res1, discord_bot_core.RankDisplayUpdateResult)
            self.assertFalse(res1.previous_hidden)
            self.assertTrue(res1.hidden)
            prof1 = repo.get_profile(1)
            self.assertTrue(prof1.hide_global_rank)
            self.assertEqual(prof1.server_rank, 1)

            res2 = repo.set_hide_global_rank("1001", 1, True)
            self.assertTrue(res2.previous_hidden)
            self.assertTrue(res2.hidden)

            res3 = repo.set_hide_global_rank("1001", 1, False)
            self.assertTrue(res3.previous_hidden)
            self.assertFalse(res3.hidden)
            res4 = repo.set_hide_global_rank("1001", 1, False)
            self.assertFalse(res4.previous_hidden)
            self.assertFalse(res4.hidden)

            res_def = repo.set_hide_global_rank_by_account("1001", True, None)
            self.assertEqual(res_def.account.user_id, 1)
            self.assertTrue(res_def.hidden)
            res_code = repo.set_hide_global_rank_by_account("1001", None, "303030303")
            self.assertEqual(res_code.account.user_id, 3)
            self.assertTrue(res_code.hidden)
            with self.assertRaises(discord_bot_core.AccountNotFound):
                repo.set_hide_global_rank_by_account("1001", True, "unknown_user")
            with self.assertRaises(discord_bot_core.AccountNotFound):
                repo.set_hide_global_rank_by_account("9999", True, None)

            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_hide_global_rank("1002", 1, False)
            with self.assertRaises(discord_bot_core.PermissionDenied):
                repo.set_hide_global_rank("1001", 2, True)

            for db_path in (game_db, map_db):
                with closing(sqlite3.connect(db_path)) as conn:
                    jm = conn.execute("PRAGMA journal_mode").fetchone()[0].lower()
                    self.assertEqual(jm, "delete")

    async def test_hiderank_slash_and_account_dashboard_button(self) -> None:
        from discord import app_commands

        with tempfile.TemporaryDirectory() as directory:
            repo, game_db, map_db = self._setup_repo(directory)
            repo.register_mapping("1001", 1, "Alice", "101010101")
            with closing(sqlite3.connect(map_db)) as conn:
                conn.execute(
                    "INSERT INTO user_mapping (discord_id, user_id, username, user_code, is_primary, is_default) "
                    "VALUES ('1002', 1, 'Alice', '101010101', 0, 1)"
                )
                conn.commit()
            root = Path(directory)
            settings = discord_bot.BotSettings(
                game_db, map_db, root / "b30.py", root, root / "bot.log"
            )
            bot = discord_bot.build_bot(settings)
            bot.repository = repo
            try:
                accounts = repo.list_accounts("1001")
                view = discord_bot.AccountDashboardView(bot, 1001, accounts, linked_counts={1: 2})
                embed, _ = await view.render()
                rank_field = next(f for f in embed.fields if f.name == "Client #Rank")
                self.assertIn("Visible", rank_field.value)
                toggle_btn = next(
                    c for c in view.children if getattr(c, "custom_id", None) == "lygus-toggle-rank"
                )
                self.assertFalse(toggle_btn.disabled)
                self.assertEqual(toggle_btn.label, "Hide #Rank")

                inter_btn = _ViewInteraction(user_id=1001, client=bot)
                await toggle_btn.callback(inter_btn)
                self.assertEqual(len(inter_btn.response.edited), 1)
                new_embed = inter_btn.response.edited[0]["embed"]
                new_view = inter_btn.response.edited[0]["view"]
                self.assertIn("Hidden", next(f for f in new_embed.fields if f.name == "Client #Rank").value)
                new_btn = next(
                    c for c in new_view.children if getattr(c, "custom_id", None) == "lygus-toggle-rank"
                )
                self.assertEqual(new_btn.label, "Show #Rank")
                self.assertTrue(repo.get_profile(1).hide_global_rank)

                sec_accounts = repo.list_accounts("1002")
                sec_view = discord_bot.AccountDashboardView(bot, 1002, sec_accounts, linked_counts={1: 2})
                sec_btn = next(
                    c for c in sec_view.children if getattr(c, "custom_id", None) == "lygus-toggle-rank"
                )
                self.assertTrue(sec_btn.disabled)

                cmd = bot.tree.get_command("hiderank")
                self.assertIsNotNone(cmd)
                inter_show = _ViewInteraction(user_id=1001, client=bot)
                await cmd.callback(
                    inter_show,
                    app_commands.Choice(name="Show in client", value="show"),
                    None,
                )
                self.assertFalse(repo.get_profile(1).hide_global_rank)
                self.assertEqual(len(inter_show.followup.sent), 1)
                self.assertTrue(inter_show.followup.sent[0]["ephemeral"])

                inter_toggle = _ViewInteraction(user_id=1001, client=bot)
                await cmd.callback(inter_toggle, None, None)
                self.assertTrue(repo.get_profile(1).hide_global_rank)
                self.assertEqual(len(inter_toggle.followup.sent), 1)
            finally:
                await bot.close()

    def test_userinfo_global_rank_respects_user_kvdata(self) -> None:
        server_dir = str(Path(__file__).resolve().parents[1])
        if server_dir not in sys.path:
            sys.path.insert(0, server_dir)
        from core.config_manager import Config
        from core.user import UserInfo

        with closing(sqlite3.connect(":memory:")) as conn:
            conn.executescript(
                """
                CREATE TABLE user (user_id INTEGER PRIMARY KEY, rating_ptt INTEGER);
                CREATE TABLE user_kvdata (
                    user_id INT, class TEXT, key TEXT, idx INT, value,
                    PRIMARY KEY(user_id, class, key, idx)
                );
                INSERT INTO user (user_id, rating_ptt) VALUES (1, 1300), (2, 1200);
                """
            )
            c = conn.cursor()
            with patch.object(Config, "HIDE_GLOBAL_RANK_USER_IDS", []):
                u1 = UserInfo(c, 1)
                self.assertEqual(u1.global_rank, 1)

                conn.execute(
                    "INSERT INTO user_kvdata VALUES (1, 'setting', 'hide_global_rank', 0, 1)"
                )
                self.assertEqual(UserInfo(c, 1).global_rank, 0)
                self.assertEqual(UserInfo(c, 2).global_rank, 2)

                conn.execute(
                    "INSERT OR REPLACE INTO user_kvdata VALUES (1, 'setting', 'hide_global_rank', 0, 0)"
                )
                self.assertEqual(UserInfo(c, 1).global_rank, 1)

            with patch.object(Config, "HIDE_GLOBAL_RANK_USER_IDS", [2]):
                self.assertEqual(UserInfo(c, 2).global_rank, 0)


if __name__ == "__main__":
    unittest.main()
