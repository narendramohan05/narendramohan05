from __future__ import annotations

import datetime as dt
import html
import io
import os
import re
from pathlib import Path

import chess
import chess.pgn
import requests
from PIL import Image, ImageDraw, ImageFont

USERNAME = "Narendramohan05"
HEADERS = {"User-Agent": "narendramohan05-profile-bot/1.0 (github.com/narendramohan05)"}

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
PIECES_DIR = ASSETS_DIR / "chess_pieces"
README_PATH = ROOT / "README.md"

OUT_GIF = ASSETS_DIR / "latest_rapid_win.gif"
OUT_CARD_DARK = ASSETS_DIR / "chess_card_dark.svg"
OUT_CARD_LIGHT = ASSETS_DIR / "chess_card_light.svg"


def fetch_json(url: str) -> dict:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.json()


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/consolab.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/consola.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def fetch_latest_rapid_win(username: str) -> dict:
    archives_data = fetch_json(f"https://api.chess.com/pub/player/{username.lower()}/games/archives")
    archives = archives_data.get("archives", [])
    for archive_url in reversed(archives):
        games = fetch_json(archive_url).get("games", [])
        for game in reversed(games):
            if game.get("time_class") != "rapid" or not game.get("pgn"):
                continue
            white = game.get("white", {})
            black = game.get("black", {})
            is_white_win = white.get("username", "").lower() == username.lower() and white.get("result") == "win"
            is_black_win = black.get("username", "").lower() == username.lower() and black.get("result") == "win"
            if is_white_win or is_black_win:
                return game
    raise RuntimeError(f"No won rapid games found for {username}")


def load_piece_sprites(size: int) -> dict[str, Image.Image]:
    sprites: dict[str, Image.Image] = {}
    piece_map = {
        "P": "wp",
        "N": "wn",
        "B": "wb",
        "R": "wr",
        "Q": "wq",
        "K": "wk",
        "p": "bp",
        "n": "bn",
        "b": "bb",
        "r": "br",
        "q": "bq",
        "k": "bk",
    }
    for symbol, code in piece_map.items():
        img = Image.open(PIECES_DIR / f"{code}.png").convert("RGBA")
        sprites[symbol] = img.resize((size, size), Image.Resampling.LANCZOS)
    return sprites


def format_result_reason(loser_result: str) -> str:
    mapping = {
        "checkmated": "Checkmate",
        "resigned": "Resignation",
        "timeout": "Timeout",
        "abandoned": "Abandoned",
    }
    return mapping.get(loser_result, "Win")


def render_game_gif(game_data: dict, output_path: Path) -> dict:
    pgn_io = io.StringIO(game_data["pgn"])
    game = chess.pgn.read_game(pgn_io)
    if game is None:
        raise RuntimeError("Could not parse game PGN")

    white = game_data["white"]
    black = game_data["black"]
    user_is_white = white.get("username", "").lower() == USERNAME.lower()
    perspective = chess.WHITE if user_is_white else chess.BLACK

    user_info = white if user_is_white else black
    opp_info = black if user_is_white else white
    reason = format_result_reason(opp_info.get("result", ""))

    sq = 48
    board_px = sq * 8  # 384
    pad_x = 12
    top_h = 44
    bot_h = 44
    width = board_px + pad_x * 2  # 408
    height = top_h + board_px + bot_h  # 472

    bg_card = (22, 27, 34)      # #161B22
    border_col = (48, 54, 61)   # #30363D
    light_sq = (238, 238, 210)  # #EEEED2
    dark_sq = (118, 150, 86)    # #769656
    hl_light = (246, 246, 105)  # #F6F669
    hl_dark = (186, 202, 68)    # #BACA44
    check_col = (224, 79, 68)   # #E04F44
    text_main = (230, 237, 243) # #E6EDF3
    text_muted = (139, 148, 158)# #8B949E
    win_green = (63, 185, 80)   # #3FB950
    pill_bg = (33, 38, 45)      # #21262D

    font_name = load_font(14, bold=True)
    font_sub = load_font(12, bold=False)
    font_pill = load_font(11, bold=True)
    font_coord = load_font(10, bold=True)
    sprites = load_piece_sprites(sq - 4)

    moves = list(game.mainline_moves())
    total_half_moves = len(moves)
    total_full_moves = (total_half_moves + 1) // 2

    def draw_frame(board: chess.Board, last_move: chess.Move | None, ply: int, is_final: bool) -> Image.Image:
        img = Image.new("RGBA", (width, height), bg_card + (255,))
        draw = ImageDraw.Draw(img)

        # Top bar (opponent)
        opp_label = f"{opp_info['username']} ({opp_info['rating']})"
        opp_dot = (240, 240, 240) if not user_is_white else (88, 96, 105)
        draw.rounded_rectangle([pad_x, 15, pad_x + 12, 27], radius=3, fill=opp_dot, outline=border_col)
        draw.text((pad_x + 18, 13), opp_label, font=font_name, fill=text_main)

        tc_raw = game_data.get("time_control", "600")
        if "+" in tc_raw:
            base, inc = tc_raw.split("+", 1)
            tc_text = f"{int(base) // 60}+{inc} RAPID"
        else:
            tc_text = f"{int(tc_raw) // 60} MIN RAPID"
        tc_w = int(draw.textlength(tc_text, font=font_pill)) + 14
        draw.rounded_rectangle([width - pad_x - tc_w, 12, width - pad_x, 30], radius=5, fill=pill_bg, outline=border_col)
        draw.text((width - pad_x - tc_w + 7, 14), tc_text, font=font_pill, fill=text_muted)

        # Board frame
        bx0, by0 = pad_x, top_h
        draw.rectangle([bx0 - 1, by0 - 1, bx0 + board_px, by0 + board_px], outline=border_col)

        hl_squares = {last_move.from_square, last_move.to_square} if last_move else set()
        king_check_sq = board.king(board.turn) if board.is_check() else None

        for rank_idx in range(8):
            for file_idx in range(8):
                sq_idx = (
                    chess.square(file_idx, 7 - rank_idx)
                    if perspective == chess.WHITE
                    else chess.square(7 - file_idx, rank_idx)
                )
                is_light = (chess.square_file(sq_idx) + chess.square_rank(sq_idx)) % 2 == 1
                if king_check_sq == sq_idx:
                    fill = check_col
                elif sq_idx in hl_squares:
                    fill = hl_light if is_light else hl_dark
                else:
                    fill = light_sq if is_light else dark_sq

                x0 = bx0 + file_idx * sq
                y0 = by0 + rank_idx * sq
                draw.rectangle([x0, y0, x0 + sq - 1, y0 + sq - 1], fill=fill)

                coord_col = dark_sq if is_light else light_sq
                if file_idx == 0:
                    rank_label = str(chess.square_rank(sq_idx) + 1)
                    draw.text((x0 + 3, y0 + 2), rank_label, font=font_coord, fill=coord_col)
                if rank_idx == 7:
                    file_label = chess.FILE_NAMES[chess.square_file(sq_idx)]
                    draw.text((x0 + sq - 9, y0 + sq - 13), file_label, font=font_coord, fill=coord_col)

                piece = board.piece_at(sq_idx)
                if piece is not None:
                    sprite = sprites[piece.symbol()]
                    img.alpha_composite(sprite, (x0 + 2, y0 + 2))

        # Bottom bar (Narendra)
        by_text = top_h + board_px + 13
        user_dot = (240, 240, 240) if user_is_white else (88, 96, 105)
        draw.rounded_rectangle([pad_x, by_text + 2, pad_x + 12, by_text + 14], radius=3, fill=user_dot, outline=border_col)
        user_label = f"{user_info['username']} ({user_info['rating']})"
        draw.text((pad_x + 18, by_text), user_label, font=font_name, fill=text_main)

        if is_final:
            status_text = f"WIN • {reason.upper()}"
            sw = int(draw.textlength(status_text, font=font_pill)) + 16
            draw.rounded_rectangle(
                [width - pad_x - sw, by_text - 1, width - pad_x, by_text + 17],
                radius=5,
                fill=win_green,
            )
            draw.text((width - pad_x - sw + 8, by_text + 1), status_text, font=font_pill, fill=(13, 17, 23))
        else:
            move_num = (ply + 1) // 2
            progress = f"Move {move_num}/{total_full_moves}"
            pw = int(draw.textlength(progress, font=font_sub))
            draw.text((width - pad_x - pw, by_text + 1), progress, font=font_sub, fill=text_muted)

        return img.convert("RGB")

    board = game.board()
    rgb_frames = [draw_frame(board, None, 0, False)]
    durations = [750]

    for idx, move in enumerate(moves, start=1):
        board.push(move)
        is_last = idx == total_half_moves
        rgb_frames.append(draw_frame(board, move, idx, is_last))
        durations.append(3000 if is_last else 520)

    # Quantize all frames against one shared palette including all board/UI colors
    sample = Image.new("RGB", (width, height * 2 + 10))
    sample.paste(rgb_frames[0], (0, 0))
    sample.paste(rgb_frames[-1], (0, height))
    sdraw = ImageDraw.Draw(sample)
    for i, col in enumerate([bg_card, border_col, light_sq, dark_sq, hl_light, hl_dark, check_col, text_main, text_muted, win_green]):
        sdraw.rectangle([i * 20, height * 2, i * 20 + 19, height * 2 + 9], fill=col)
    master_palette = sample.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    frames = [f.quantize(palette=master_palette, dither=Image.Dither.NONE) for f in rgb_frames]

    frames[0].save(
        output_path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=False,
    )

    end_ts = game_data.get("end_time", 0)
    date_str = dt.datetime.fromtimestamp(end_ts, tz=dt.timezone.utc).strftime("%b %d, %Y") if end_ts else ""
    return {
        "url": game_data.get("url", f"https://www.chess.com/member/{USERNAME.lower()}"),
        "user_rating": user_info.get("rating", ""),
        "opp_username": opp_info.get("username", ""),
        "opp_rating": opp_info.get("rating", ""),
        "color": "White" if user_is_white else "Black",
        "reason": reason,
        "moves": total_full_moves,
        "date": date_str,
    }


def build_chess_card_svg(stats: dict, latest_win: dict, dark: bool) -> str:
    if dark:
        bg = "#0D1117"
        card_bg = "#161B22"
        border = "#30363D"
        text = "#E6EDF3"
        muted = "#8B949E"
        blue = "#58A6FF"
        green = "#3FB950"
        gold = "#E3B341"
        coral = "#F85149"
        pill_text = "#0D1117"
    else:
        bg = "#FFFFFF"
        card_bg = "#F6F8FA"
        border = "#D0D7DE"
        text = "#1F2328"
        muted = "#656D76"
        blue = "#0969DA"
        green = "#1A7F37"
        gold = "#9A6700"
        coral = "#CF222E"
        pill_text = "#FFFFFF"

    def mode_block(key: str) -> tuple[int, int, int, int, int]:
        m = stats.get(key, {})
        last_r = m.get("last", {}).get("rating", 0)
        best_r = m.get("best", {}).get("rating", last_r)
        rec = m.get("record", {})
        return last_r, best_r, rec.get("win", 0), rec.get("draw", 0), rec.get("loss", 0)

    r_cur, r_best, r_w, r_d, r_l = mode_block("chess_rapid")
    b_cur, b_best, b_w, b_d, b_l = mode_block("chess_blitz")
    u_cur, u_best, u_w, u_d, u_l = mode_block("chess_bullet")
    p_best = stats.get("tactics", {}).get("highest", {}).get("rating", 0)

    tot_w = r_w + b_w + u_w
    tot_d = r_d + b_d + u_d
    tot_l = r_l + b_l + u_l
    tot_g = max(tot_w + tot_d + tot_l, 1)
    win_pct = (tot_w / tot_g) * 100

    bar_w = 412
    w_px = round(bar_w * (tot_w / tot_g))
    d_px = round(bar_w * (tot_d / tot_g))
    l_px = max(bar_w - w_px - d_px, 0)

    opp_str = html.escape(f"vs {latest_win['opp_username']} ({latest_win['opp_rating']})")
    meta_str = html.escape(
        f"As {latest_win['color']} • {latest_win['reason']} • {latest_win['moves']} moves • {latest_win['date']}"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="460" height="390" viewBox="0 0 460 390" fill="none">
  <rect x="0.5" y="0.5" width="459" height="389" rx="10" fill="{bg}" stroke="{border}"/>

  <!-- Header -->
  <g transform="translate(24, 24)">
    <rect x="0" y="0" width="28" height="28" rx="6" fill="{green}"/>
    <path d="M14 5.5c-1.8 0-3.2 1.4-3.2 3.1 0 1 .5 1.9 1.2 2.4l-2.3 1.5c0 .7.2 1.2.6 1.6-.2.9-.7 3.1-3.3 5-.6.5-1 1.2-1.2 2.1v1.3h16.4v-1.3c-.2-.9-.6-1.6-1.2-2.1-2.6-1.9-3.1-4.1-3.3-5 .4-.4.6-.9.6-1.6l-2.3-1.5c.7-.5 1.2-1.4 1.2-2.4 0-1.7-1.4-3.1-3.2-3.1z" fill="{pill_text}"/>
    <text x="38" y="13" fill="{text}" font-family="system-ui,-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="15" font-weight="700">Chess.com Profile</text>
    <text x="38" y="28" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="11">@Narendramohan05</text>
    <rect x="336" y="4" width="76" height="20" rx="10" fill="{card_bg}" stroke="{border}"/>
    <circle cx="348" cy="14" r="3.5" fill="{green}"/>
    <text x="357" y="18" fill="{text}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10" font-weight="600">ONLINE</text>
  </g>

  <!-- 2x2 Rating Grid -->
  <g transform="translate(24, 72)">
    <!-- Rapid -->
    <rect x="0" y="0" width="198" height="78" rx="8" fill="{card_bg}" stroke="{border}"/>
    <text x="14" y="22" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="11" font-weight="600">RAPID</text>
    <text x="184" y="22" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">Peak {r_best}</text>
    <text x="14" y="52" fill="{green}" font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="24" font-weight="700">{r_cur}</text>
    <text x="184" y="52" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">{r_w}W-{r_l}L</text>

    <!-- Blitz -->
    <rect x="214" y="0" width="198" height="78" rx="8" fill="{card_bg}" stroke="{border}"/>
    <text x="228" y="22" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="11" font-weight="600">BLITZ</text>
    <text x="398" y="22" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">Peak {b_best}</text>
    <text x="228" y="52" fill="{blue}" font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="24" font-weight="700">{b_cur}</text>
    <text x="398" y="52" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">{b_w}W-{b_l}L</text>

    <!-- Bullet -->
    <rect x="0" y="90" width="198" height="78" rx="8" fill="{card_bg}" stroke="{border}"/>
    <text x="14" y="112" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="11" font-weight="600">BULLET</text>
    <text x="184" y="112" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">Peak {u_best}</text>
    <text x="14" y="142" fill="{text}" font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="24" font-weight="700">{u_cur}</text>
    <text x="184" y="142" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">{u_w}W-{u_l}L</text>

    <!-- Puzzles -->
    <rect x="214" y="90" width="198" height="78" rx="8" fill="{card_bg}" stroke="{border}"/>
    <text x="228" y="112" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="11" font-weight="600">PUZZLES</text>
    <text x="398" y="112" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">Tactics</text>
    <text x="228" y="142" fill="{gold}" font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="24" font-weight="700">{p_best}</text>
    <text x="398" y="142" text-anchor="end" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10">Highest</text>
  </g>

  <!-- Overall Record Bar -->
  <g transform="translate(24, 258)">
    <text x="0" y="0" fill="{text}" font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="12" font-weight="600">All-Time Record ({tot_g} games)</text>
    <text x="412" y="0" text-anchor="end" fill="{green}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="12" font-weight="700">{win_pct:.1f}% Win Rate</text>
    <clipPath id="barClip"><rect x="0" y="10" width="{bar_w}" height="10" rx="5"/></clipPath>
    <g clip-path="url(#barClip)">
      <rect x="0" y="10" width="{w_px}" height="10" fill="{green}"/>
      <rect x="{w_px}" y="10" width="{d_px}" height="10" fill="{muted}"/>
      <rect x="{w_px + d_px}" y="10" width="{l_px + 4}" height="10" fill="{coral}"/>
    </g>
    <text x="0" y="36" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10.5">{tot_w} Wins • {tot_d} Draws • {tot_l} Losses</text>
  </g>

  <!-- Latest Rapid Win Spotlight -->
  <g transform="translate(24, 310)">
    <rect x="0" y="0" width="412" height="58" rx="8" fill="{card_bg}" stroke="{border}"/>
    <rect x="12" y="11" width="118" height="16" rx="4" fill="{green}"/>
    <text x="71" y="22.5" text-anchor="middle" fill="{pill_text}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="9.5" font-weight="700">LATEST RAPID WIN</text>
    <text x="138" y="23" fill="{text}" font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="12.5" font-weight="600">{opp_str}</text>
    <text x="12" y="44" fill="{muted}" font-family="ui-monospace,SFMono-Regular,Consolas,monospace" font-size="10.5">{meta_str}</text>
  </g>
</svg>
"""


def update_readme_latest_win_link(latest_win: dict) -> None:
    if not README_PATH.exists():
        return
    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        r"<!-- CHESS_LATEST_WIN_START -->.*?<!-- CHESS_LATEST_WIN_END -->",
        re.DOTALL,
    )
    replacement = (
        f"<!-- CHESS_LATEST_WIN_START -->\n"
        f'      <a href="{latest_win["url"]}">\n'
        f'        <img src="assets/latest_rapid_win.gif" width="320" alt="Latest Rapid Win vs {latest_win["opp_username"]}"/>\n'
        f"      </a>\n"
        f"      <!-- CHESS_LATEST_WIN_END -->"
    )
    if pattern.search(content):
        updated = pattern.sub(replacement, content)
        if updated != content:
            README_PATH.write_text(updated, encoding="utf-8")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    stats = fetch_json(f"https://api.chess.com/pub/player/{USERNAME.lower()}/stats")
    game_data = fetch_latest_rapid_win(USERNAME)
    latest_win = render_game_gif(game_data, OUT_GIF)

    OUT_CARD_DARK.write_text(build_chess_card_svg(stats, latest_win, dark=True), encoding="utf-8")
    OUT_CARD_LIGHT.write_text(build_chess_card_svg(stats, latest_win, dark=False), encoding="utf-8")
    update_readme_latest_win_link(latest_win)
    print(f"Updated {OUT_GIF.name}, {OUT_CARD_DARK.name}, {OUT_CARD_LIGHT.name}: {latest_win}")


if __name__ == "__main__":
    main()
