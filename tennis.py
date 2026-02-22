#!/usr/bin/env python3
"""
PONG ◈ CYBER EDITION
  W / S  or  ↑ / ↓  : move paddle
  R                  : restart
  ESC                : quit
"""
import os
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1"
import pygame
import sys, math, random

# ══════════════════════════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════════════════════════
W, H      = 960, 620
FPS       = 60
WIN_SCORE = 7

# ── Cyberpunk palette ──────────────────────────────────────────
BG       = (5,   5,  18)
C_GRID   = (13, 13,  36)
C_PLAYER = (0,  210, 255)   # cyan
C_CPU    = (255,  40, 130)  # hot-pink
C_BALL   = (255, 255, 240)  # warm-white
C_PURPLE = (110,  55, 255)  # trail accent
C_WHITE  = (255, 255, 255)
C_DIM    = (55,  55,  95)

# ── Physics ───────────────────────────────────────────────────
PW, PH   = 11, 90       # paddle size
BR       = 9            # ball radius
BASE_SPD = 5.8
MAX_SPD  = 14.0
AI_VEL   = 6.4
TRAIL    = 26


# ══════════════════════════════════════════════════════════════
#  LOW-LEVEL HELPERS
# ══════════════════════════════════════════════════════════════
def lerp_c(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def glow_rect(surf, color, rect, layers=10, base_alpha=90):
    """Single-surface neon glow around a rect."""
    pad = layers * 4
    s   = pygame.Surface((rect.width + pad * 2, rect.height + pad * 2), pygame.SRCALPHA)
    for i in range(layers, 0, -1):
        a = int(base_alpha * (i / layers) ** 2)
        ex = (layers - i) * 4
        r  = pygame.Rect(ex, ex, rect.width + (pad - ex) * 2, rect.height + (pad - ex) * 2)
        pygame.draw.rect(s, (*color, a), r, border_radius=i + 4)
    pygame.draw.rect(s, (*color, 255),
                     pygame.Rect(pad, pad, rect.width, rect.height), border_radius=5)
    surf.blit(s, (rect.x - pad, rect.y - pad))


def glow_circle(surf, color, cx, cy, radius, layers=12, base_alpha=110):
    """Single-surface neon glow around a circle."""
    cx, cy = int(cx), int(cy)
    pad    = layers * 3
    sz     = radius + pad
    s      = pygame.Surface((sz * 2, sz * 2), pygame.SRCALPHA)
    ctr    = (sz, sz)
    for i in range(layers, 0, -1):
        a = int(base_alpha * (i / layers) ** 1.5)
        pygame.draw.circle(s, (*color, a), ctr, radius + i * 2)
    pygame.draw.circle(s, (*color, 255), ctr, radius)
    pygame.draw.circle(s, (255, 255, 255, 210), ctr, max(2, radius - 3))
    surf.blit(s, (cx - sz, cy - sz))


# ══════════════════════════════════════════════════════════════
#  PARTICLES
# ══════════════════════════════════════════════════════════════
class Particle:
    __slots__ = ("x","y","vx","vy","color","life","max_life","size","grav")

    def __init__(self, x, y, color, vx, vy, life, size, grav=0.0):
        self.x, self.y   = float(x), float(y)
        self.vx, self.vy = vx, vy
        self.color       = color
        self.life = self.max_life = life
        self.size        = size
        self.grav        = grav

    def tick(self):
        self.x  += self.vx;  self.y  += self.vy
        self.vx *= 0.93;     self.vy  = self.vy * 0.93 + self.grav
        self.life -= 1
        return self.life > 0

    def draw(self, surf):
        t     = self.life / self.max_life
        alpha = int(255 * t)
        sz    = max(1, int(self.size * t ** 0.6))
        s     = pygame.Surface((sz * 2, sz * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, (*self.color, alpha), (sz, sz), sz)
        surf.blit(s, (int(self.x) - sz, int(self.y) - sz))


class FX:
    """Particle system."""
    def __init__(self):
        self._pool: list[Particle] = []

    def burst(self, x, y, color, n=22, spd=6, sz=4, grav=0.06):
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            v   = random.uniform(spd * 0.25, spd)
            self._pool.append(Particle(
                x, y, color,
                math.cos(ang) * v, math.sin(ang) * v,
                random.randint(25, 55), random.uniform(2, sz), grav
            ))

    def streak(self, x, y, color, sz=3):
        """Ball motion trail puff."""
        self._pool.append(Particle(
            x + random.uniform(-2, 2),
            y + random.uniform(-2, 2),
            color,
            random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3),
            random.randint(7, 18), random.uniform(1.5, sz)
        ))

    def update_draw(self, surf):
        self._pool = [p for p in self._pool if p.tick()]
        for p in self._pool:
            p.draw(surf)


# ══════════════════════════════════════════════════════════════
#  PADDLE
# ══════════════════════════════════════════════════════════════
class Paddle:
    def __init__(self, x, y, color, is_left):
        self.rect    = pygame.Rect(x, y, PW, PH)
        self.color   = color
        self.is_left = is_left
        self.score   = 0
        self.flash   = 0

    def move(self, dy):
        self.rect.y = clamp(self.rect.y + dy, 0, H - PH)

    def on_hit(self):
        self.flash = 12

    def draw(self, surf):
        extra_layers = 4 if self.flash > 0 else 0
        extra_alpha  = self.flash * 8
        glow_rect(surf, self.color, self.rect,
                  layers=12 + extra_layers, base_alpha=90 + extra_alpha)
        # main body with brightness boost on flash
        col = tuple(min(255, c + self.flash * 12) for c in self.color)
        pygame.draw.rect(surf, col, self.rect, border_radius=5)
        # inner highlight stripe
        hw = 3
        hx = self.rect.x + 2 if self.is_left else self.rect.right - hw - 2
        hs = pygame.Surface((hw, self.rect.height - 6), pygame.SRCALPHA)
        hs.fill((255, 255, 255, 65))
        surf.blit(hs, (hx, self.rect.y + 3))
        if self.flash > 0:
            self.flash -= 1


# ══════════════════════════════════════════════════════════════
#  BALL
# ══════════════════════════════════════════════════════════════
class Ball:
    def __init__(self):
        self.trail: list[tuple[float, float]] = []
        self.reset()

    def reset(self, direction=1):
        self.x = float(W // 2)
        self.y = float(H // 2)
        angle  = random.uniform(-28, 28)
        rad    = math.radians(angle)
        self.speed = BASE_SPD
        self.vx = direction * self.speed * math.cos(rad)
        self.vy =              self.speed * math.sin(rad)
        self.trail.clear()

    @property
    def rect(self):
        return pygame.Rect(int(self.x) - BR, int(self.y) - BR, BR * 2, BR * 2)

    def update(self):
        self.trail.append((self.x, self.y))
        if len(self.trail) > TRAIL:
            self.trail.pop(0)
        self.x += self.vx
        self.y += self.vy
        if self.y - BR <= 0:
            self.y = BR;      self.vy = abs(self.vy)
        if self.y + BR >= H:
            self.y = H - BR;  self.vy = -abs(self.vy)

    def bounce(self, paddle: Paddle):
        rel    = clamp((self.y - paddle.rect.centery) / (PH / 2), -1.0, 1.0)
        angle  = rel * 65
        rad    = math.radians(angle)
        self.speed = min(self.speed + 0.5, MAX_SPD)
        d      = -1 if self.vx > 0 else 1
        self.vx = d      * self.speed * math.cos(rad)
        self.vy =          self.speed * math.sin(rad)
        paddle.on_hit()

    def draw(self, surf, fx: FX):
        n = len(self.trail)
        # motion trail
        for i, (tx, ty) in enumerate(self.trail):
            t   = i / max(n, 1)
            a   = int(160 * t ** 1.8)
            sz  = max(1, int(BR * t * 0.65))
            col = lerp_c(C_PURPLE, C_BALL, t)
            s   = pygame.Surface((sz * 2, sz * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*col, a), (sz, sz), sz)
            surf.blit(s, (int(tx) - sz, int(ty) - sz))
        # smoke puff every other frame
        fx.streak(self.x, self.y, C_PURPLE)
        # glowing ball core
        glow_circle(surf, C_BALL, self.x, self.y, BR)


# ══════════════════════════════════════════════════════════════
#  GAME
# ══════════════════════════════════════════════════════════════
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("PONG  ◈  CYBER EDITION")
        self.clock  = pygame.time.Clock()
        self.tick   = 0

        # fonts
        self.f_score = pygame.font.SysFont("monospace", 96, bold=True)
        self.f_large = pygame.font.SysFont("monospace", 40, bold=True)
        self.f_med   = pygame.font.SysFont("monospace", 26, bold=True)
        self.f_small = pygame.font.SysFont("monospace", 17)

        self._bg = self._build_bg()
        self._new_game()

    # ── background (pre-rendered) ──────────────────────────────
    def _build_bg(self):
        s = pygame.Surface((W, H))
        s.fill(BG)
        # grid
        for x in range(0, W, 44):
            pygame.draw.line(s, C_GRID, (x, 0), (x, H))
        for y in range(0, H, 44):
            pygame.draw.line(s, C_GRID, (0, y), (W, y))
        # subtle corner arcs
        for cx, cy in [(0, 0), (W, 0), (0, H), (W, H)]:
            for r in range(50, 170, 28):
                a  = max(0, 55 - r // 4)
                tmp = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(tmp, (*C_PURPLE, a), (r, r), r, 2)
                s.blit(tmp, (cx - r, cy - r))
        # center circle (faint)
        cc = pygame.Surface((160, 160), pygame.SRCALPHA)
        pygame.draw.circle(cc, (*C_DIM, 55), (80, 80), 79, 2)
        s.blit(cc, (W // 2 - 80, H // 2 - 80))
        return s

    def _draw_net(self, surf):
        """Pulsing dashed net."""
        pulse = 0.5 + 0.5 * math.sin(self.tick * 0.06)
        dash, gap = 22, 12
        y = 0
        while y < H:
            seg_h = min(dash, H - y)
            for thick, alpha_factor in [(10, 0.25), (5, 0.5), (2, 1.0)]:
                alpha = int(80 * alpha_factor * (0.7 + 0.3 * pulse))
                seg = pygame.Surface((thick, seg_h), pygame.SRCALPHA)
                seg.fill((*C_WHITE, alpha))
                surf.blit(seg, (W // 2 - thick // 2, y))
            y += dash + gap

    # ── new game / round ──────────────────────────────────────
    def _new_game(self):
        self.player = Paddle(30, H // 2 - PH // 2, C_PLAYER, is_left=True)
        self.cpu    = Paddle(W - 30 - PW, H // 2 - PH // 2, C_CPU, is_left=False)
        self.ball   = Ball()
        self.fx     = FX()
        self.state  = "playing"
        self.shake  = 0
        self.sc_flash = [0, 0]    # score highlight timer

    # ── main loop ─────────────────────────────────────────────
    def run(self):
        while True:
            self.clock.tick(FPS)
            self.tick += 1
            self._events()
            if self.state == "playing":
                self._update()
            self._draw()

    def _events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pygame.quit(); sys.exit()
                if e.key == pygame.K_r:
                    self._new_game()
                if self.state == "gameover" and e.key == pygame.K_RETURN:
                    self._new_game()

    def _update(self):
        # player input
        keys = pygame.key.get_pressed()
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            self.player.move(-7)
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            self.player.move(7)

        # CPU AI
        tgt  = self.ball.y if self.ball.vx > 0 else H / 2
        diff = tgt - self.cpu.rect.centery
        self.cpu.move(clamp(diff, -AI_VEL, AI_VEL))

        self.ball.update()

        # paddle collisions
        if self.ball.vx < 0 and self.ball.rect.colliderect(self.player.rect):
            self.ball.x = self.player.rect.right + BR + 1
            self.ball.bounce(self.player)
            self.fx.burst(self.ball.x, self.ball.y, C_PLAYER, n=18, spd=5, sz=5)

        if self.ball.vx > 0 and self.ball.rect.colliderect(self.cpu.rect):
            self.ball.x = self.cpu.rect.left - BR - 1
            self.ball.bounce(self.cpu)
            self.fx.burst(self.ball.x, self.ball.y, C_CPU, n=18, spd=5, sz=5)

        # scoring
        if self.ball.x + BR < 0:
            self._award(1)          # CPU scores
        elif self.ball.x - BR > W:
            self._award(0)          # Player scores

        if self.shake > 0:
            self.shake -= 1

    def _award(self, scorer_idx):
        """scorer_idx: 0=player, 1=cpu"""
        paddles = [self.player, self.cpu]
        colors  = [C_PLAYER, C_CPU]
        paddles[scorer_idx].score += 1
        self.sc_flash[scorer_idx] = 22
        self.shake = 14
        burst_x = W // 4 if scorer_idx == 0 else 3 * W // 4
        self.fx.burst(burst_x, H // 2, colors[scorer_idx], n=50, spd=9, sz=7, grav=0.1)

        if paddles[scorer_idx].score >= WIN_SCORE:
            self.state = "gameover"
        else:
            # serve toward the side that conceded
            direction = -1 if scorer_idx == 0 else 1
            self.ball.reset(direction=direction)

    # ── rendering ─────────────────────────────────────────────
    def _draw(self):
        ox = random.randint(-self.shake, self.shake) if self.shake else 0
        oy = random.randint(-self.shake, self.shake) if self.shake else 0

        canvas = pygame.Surface((W, H))
        canvas.blit(self._bg, (0, 0))
        self._draw_net(canvas)
        self.fx.update_draw(canvas)
        self.player.draw(canvas)
        self.cpu.draw(canvas)
        self.ball.draw(canvas, self.fx)
        self._draw_hud(canvas)
        if self.state == "gameover":
            self._draw_gameover(canvas)

        self.screen.blit(canvas, (ox, oy))
        pygame.display.flip()

    def _draw_hud(self, surf):
        # ── scores ──────────────────────────────────────────
        for i, (paddle, color) in enumerate([(self.player, C_PLAYER), (self.cpu, C_CPU)]):
            flash = self.sc_flash[i]
            col   = C_WHITE if flash > 0 else color
            scale = 1.0 + 0.35 * (flash / 22) if flash > 0 else 1.0

            sc_s = self.f_score.render(str(paddle.score), True, col)
            if scale != 1.0:
                nw = int(sc_s.get_width() * scale)
                nh = int(sc_s.get_height() * scale)
                sc_s = pygame.transform.smoothscale(sc_s, (nw, nh))

            x = W // 4 - sc_s.get_width() // 2 if i == 0 else 3 * W // 4 - sc_s.get_width() // 2
            surf.blit(sc_s, (x, 14))
            if flash > 0:
                self.sc_flash[i] -= 1

        # ── player labels ───────────────────────────────────
        p_lbl = self.f_med.render("PLAYER", True, C_PLAYER)
        c_lbl = self.f_med.render("CPU",    True, C_CPU)
        surf.blit(p_lbl, (W // 4  - p_lbl.get_width() // 2, 116))
        surf.blit(c_lbl, (3*W//4 - c_lbl.get_width() // 2, 116))

        # ── speed bar ───────────────────────────────────────
        t_spd = clamp((self.ball.speed - BASE_SPD) / (MAX_SPD - BASE_SPD), 0, 1)
        bw    = 180
        bx    = W // 2 - bw // 2
        by    = H - 26

        # track
        pygame.draw.rect(surf, C_DIM, (bx, by, bw, 7), border_radius=4)
        # fill with gradient color
        if t_spd > 0:
            fw  = int(bw * t_spd)
            col = lerp_c(C_PLAYER, C_CPU, t_spd)
            pygame.draw.rect(surf, col, (bx, by, fw, 7), border_radius=4)
            # glow on fill edge
            if fw > 4:
                gs = pygame.Surface((8, 7), pygame.SRCALPHA)
                gs.fill((*col, 120))
                surf.blit(gs, (bx + fw - 4, by))

        spd_lbl = self.f_small.render("BALL SPEED", True, C_DIM)
        surf.blit(spd_lbl, (W // 2 - spd_lbl.get_width() // 2, H - 46))

        # ── controls hint ───────────────────────────────────
        hint = self.f_small.render("W/S · ↑/↓  move    R  restart    ESC  quit", True, C_DIM)
        surf.blit(hint, (W // 2 - hint.get_width() // 2, H - 16))

    def _draw_gameover(self, surf):
        # dim overlay
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 185))
        surf.blit(ov, (0, 0))

        winner_player = self.player.score >= WIN_SCORE
        w_col  = C_PLAYER if winner_player else C_CPU
        w_text = "PLAYER  WINS" if winner_player else "CPU  WINS"

        # neon text glow
        glow_s = self.f_large.render(w_text, True, w_col)
        for dx in range(-3, 4, 2):
            for dy in range(-3, 4, 2):
                g = pygame.Surface(glow_s.get_size(), pygame.SRCALPHA)
                g.fill((0, 0, 0, 0))
                dim = tuple(c // 3 for c in w_col)
                dim_s = self.f_large.render(w_text, True, dim)
                surf.blit(dim_s, (W // 2 - glow_s.get_width() // 2 + dx,
                                  H // 2 - 52 + dy))

        surf.blit(glow_s, (W // 2 - glow_s.get_width() // 2, H // 2 - 52))

        # final score
        fs = f"{self.player.score}  –  {self.cpu.score}"
        fs_s = self.f_med.render(fs, True, C_WHITE)
        surf.blit(fs_s, (W // 2 - fs_s.get_width() // 2, H // 2 + 14))

        sub = self.f_small.render("PRESS  ENTER  TO  PLAY  AGAIN", True, C_DIM)
        # pulsing alpha
        pulse_a = int(180 + 75 * math.sin(self.tick * 0.1))
        sub_s   = pygame.Surface(sub.get_size(), pygame.SRCALPHA)
        sub_s.blit(sub, (0, 0))
        sub_s.set_alpha(pulse_a)
        surf.blit(sub_s, (W // 2 - sub.get_width() // 2, H // 2 + 60))


# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    Game().run()
