import pygame
from abc import ABC, abstractmethod
import json, re, subprocess, sys
from pathlib import Path
import random

# tkinter es el gestor de ventanas de python
import tkinter as tk
from tkinter import ttk
WINDOW_SCALE = 3
DESIGN_WIDTH, DESIGN_HEIGHT = 320, 240
aviable_scales = [1,2,3,4,5]

def get_available_refresh_rates(display_index=0):

    """
    Devuelve una lista de enteros con las tasas de refresco disponibles
    para el monitor indicado (por defecto, 0). Incluye 'Auto' como None al inicio.
    Requiere pygame 2.x con SDL2; si no está disponible, usa una lista común.
    """
    
    rates = set()
    try:
        # Estas APIs existen en pygame._sdl2.video (pygame 2.x)4
        from pygame._sdl2.video import get_display_modes
        for mode in get_display_modes(display_index):
            # mode es un DisplayMode con atributos .w, .h, .refresh_rate, etc.
            if getattr(mode, "refresh_rate", 0):
                rates.add(int(mode.refresh_rate))
    except Exception:
        # Fallback si _sdl2 no está disponible o da error
        rates.update([ 24, 30, 48, 60, 75, 120, 144, 165, 240])

    # ordenar y preparar para combobox (string), dejando "Auto" primero
    ordered = sorted(rates)
    return ["Auto"] + [str(r) for r in ordered]

def ask_fullscreen_choice():
    root = tk.Tk()
    root.title("Opciones de pantalla")
    root.resizable(False, False)
    
    available_rates = get_available_refresh_rates(display_index=0)
    rate_var = tk.StringVar(value=available_rates[0])  # "Auto"

    var = tk.StringVar(value="Windowed")
    scalevar = tk.StringVar(value="Scale")
    
    lbl = tk.Label(root, text="Selecciona modo de pantalla:")
    lbl.pack(padx=12, pady=(12, 6))

    combo = ttk.Combobox(root, textvariable=var,
                         values=["Windowed", "Fullscreen"],
                         state="readonly", width=18)
    combo.pack(padx=12, pady=(0, 8))
    combo.current(0)

    
    lbl_rate = tk.Label(root, text="Tasa de refresco:")
    lbl_rate.pack(padx=12, pady=(0, 6))

    combo_rate = ttk.Combobox(root, textvariable=rate_var,
                              values=available_rates,
                              state="readonly", width=18)
    combo_rate.pack(padx=12, pady=(0, 8))
    combo_rate.current(0)  # "Auto"

    lbl_scale = tk.Label(root, text="Resolucion del juego:")
    lbl_scale.pack(padx=12, pady=(0, 6))
        
    combo2 = ttk.Combobox(root, textvariable=scalevar,
                         values=["320x240 (x1)","640x480 (x2)","1024x768 (x3)","1280x960 (x4)"],
                         state="readonly", width=18)
    
    combo2.pack(padx=12, pady=(0, 8))
    combo2.current(1) # 640x480 (x2)
    
    # estructura de resultado ahora incluye 'refresh_rate' y 'scale'
    result = {"fullscreen": False, "refresh_rate": None, "scale": None}
    def on_ok():    
        result["fullscreen"] = (var.get() == "Fullscreen")
        sel = rate_var.get()
        result["refresh_rate"] = None if sel == "Auto" else int(sel)
        root.destroy()
        scl = scalevar.get()
        if scl == "320x240 (x1)":
            result["scale"] = 1
        elif scl == "640x480 (x2)":
            result["scale"] = 2
        elif scl == "1024x768 (x3)":
            result["scale"] = 3
        elif scl == "1280x960 (x4)":
            result["scale"] = 4
        else:
            result["scale"] = 2
        print(f'{result["fullscreen"]},{result["refresh_rate"]},{result["scale"]}')    
    def on_cancel():
        root.destroy()

    btn_frame = tk.Frame(root)
    btn_frame.pack(pady=(0, 12))
    tk.Button(btn_frame, text="OK", width=8, command=on_ok).pack(side="left", padx=6)
    tk.Button(btn_frame, text="Cancelar", width=8, command=on_cancel).pack(side="left", padx=6)

    # centrar ventana
    root.update_idletasks()
    w = root.winfo_width()
    h = root.winfo_height()
    ws = root.winfo_screenwidth()
    hs = root.winfo_screenheight()
    x = (ws // 2) - (w // 2)
    y = (hs // 2) - (h // 2)
    root.geometry(f"+{x}+{y}")
    root.mainloop()

    # ahora devolvemos ambos valores
    return result["fullscreen"], result["refresh_rate"],result["scale"] 

# pregunta la configuracion inicial
start_fullscreen, chosen_refresh, chosen_scale = ask_fullscreen_choice()

# pygame setup
pygame.init()
pygame.mixer.init()

flags = 0
if start_fullscreen:
    flags |= pygame.FULLSCREEN

# screen = pygame.display.set_mode((320, 240), pygame.FULLSCREEN)
flags = pygame.FULLSCREEN
WINDOW_WIDTH, WINDOW_HEIGHT = DESIGN_WIDTH*chosen_scale, DESIGN_HEIGHT*chosen_scale
try:
    if start_fullscreen:
        screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT), flags, vsync=1)
    else:
        screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT), 0, vsync=1)
except TypeError:
    # versiones antiguas de pygame sin vsync param
    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT), flags)
    
clock = pygame.time.Clock()
running = True
dt = 0

player_pos = pygame.Vector2(screen.get_width() / 2, screen.get_height() / 2)
pygame.display.set_caption("Cats Revenge")

render_surface = pygame.Surface((DESIGN_WIDTH, DESIGN_HEIGHT))

class AsepriteSheet(pygame.sprite.Sprite):
    def __init__(self, json_path):
        self.json_path = Path(json_path)
        with open(self.json_path, "r", encoding="utf-8") as f:
            self.data = json.load(f)

        # Cargar sheet de imagen (meta.image = "marcus.png")
        sheet_name = self.data["meta"]["image"]  # "marcus.png"
        self.sheet_surf = pygame.image.load(self.json_path.with_name(sheet_name)).convert_alpha()

        # ---- Manejar Fotogramas (ordenados por sufijo numérico) ----
        numbered = []
        for name, fr in self.data["frames"].items():
            m = re.search(r"(\d+)\.aseprite$", name)
            idx = int(m.group(1)) if m else 0
            numbered.append((idx, fr))
        numbered.sort(key=lambda t: t[0])

        self.frames = []      # lista de Surfaces
        self.durations = []   # lista de duraciones (ms)

        for _, fr in numbered:
            x, y = fr["frame"]["x"], fr["frame"]["y"]
            w, h = fr["frame"]["w"], fr["frame"]["h"]
            duration = fr.get("duration", 100)
            rect = pygame.Rect(x, y, w, h)

            frame = pygame.Surface((w, h), pygame.SRCALPHA)
            frame.blit(self.sheet_surf, (0, 0), rect)

            self.frames.append(frame)
            self.durations.append(duration)
        
        # ---- Construir tags → índices ----
        self.tags = {}
        for tag in self.data["meta"].get("frameTags", []):
            start, end = tag["from"], tag["to"]
            name = tag["name"]
            direction = tag.get("direction", "forward")
            if direction == "forward":
                indices = list(range(start, end + 1))
            elif direction == "reverse":
                indices = list(range(end, start - 1, -1))
            elif direction == "pingpong":
                # sin repetir extremos
                indices = list(range(start, end + 1)) + list(range(end - 1, start, -1))
            else:
                indices = list(range(start, end + 1))
            self.tags[name] = indices

    def get_animation(self, tag_name, *, flip_x=False, loop=True):
        """Devuelve una animación por nombre de tag (p.ej., 'Idle'), con opciones de flip y bucle.

        Parameters
        ----------
        tag_name : str
            Nombre del tag en el archivo Aseprite.
        flip_x : bool, optional
            Si se debe voltear horizontalmente, por defecto False.
        loop : bool, optional
            Determina si la animación se reproduce en bucle o sólo una vez.
        """
        if tag_name not in self.tags:
            raise KeyError(f"Tag '{tag_name}' no encontrado. Disponibles: {list(self.tags.keys())}")
        indices = self.tags[tag_name]
        frames = [self.frames[i] for i in indices]
        durations = [self.durations[i] for i in indices]
        return Animation(frames, durations, flip_x=flip_x, loop=loop)

class Animation:
    def __init__(self, frames, durations_ms, *, flip_x=False, loop=True):
        """Representa una animación ciclada o de un solo pase.

        Parameters
        ----------
        frames : list[Surface]
            Lista de superficies que componen la animación.
        durations_ms : list[int]
            Duración de cada fotograma en milisegundos.
        flip_x : bool, optional
            Voltear horizontalmente los fotogramas, por defecto False.
        loop : bool, optional
            Si la animación se repite en bucle (True) o se detiene en el
            último fotograma (False).
        """
        self.original_frames = frames
        self.durations = durations_ms
        self.index = 0
        self.accum = 0
        self.finished = False
        # bucle habilitado o no
        self.loop = bool(loop)

        self._cache = {
            False: self.original_frames,
            True:  None,  # se construye bajo demanda
        }
        self.flip_x = None
        self.set_flip(flip_x)

    # ------------- Control de tiempo -------------
    def update(self, dt_ms):
        if not self.frames:
            return
        # si la animación ya llegó al último fotograma y no es bucle, no avanzamos
        if not self.loop and self.index == len(self.frames) - 1:
            self.finished = True
            return

        self.accum += dt_ms
        while self.accum >= self.durations[self.index]:
            self.accum -= self.durations[self.index]
            self.index += 1
            if self.index >= len(self.frames):
                if self.loop:
                    self.index = 0
                else:
                    # permanecer en el último fotograma
                    self.index = len(self.frames) - 1
                    break

    def current_frame(self):
        if not self.frames:
            return None
        return self.frames[self.index]

    # ------------- Flip dinámico -------------
    def set_flip(self, flip_x: bool):
        """Activa/desactiva flip horizontal. Construye y guarda en caché si no existe."""
        if flip_x == self.flip_x and hasattr(self, "frames"):
            return
        self.flip_x = flip_x
        if self._cache[self.flip_x] is None:
            # construir
            flipped = [pygame.transform.flip(f, True, False) for f in self.original_frames]
            self._cache[self.flip_x] = flipped
        self.frames = self._cache[self.flip_x]
        # conservar el índice actual dentro del rango
        if self.index >= len(self.frames):
            self.index = 0

    def set_loop(self, loop: bool):
        """Cambiar dinamicamente si la animación debe buclear."""
        self.loop = bool(loop)

# Clase Base del enemigo, Servirá para crear diferentes tipos de enemigos con distintas animaciones y stats
"""
⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀

Clase enemigo: Esta clase es la base de todos los enemigos, aquí se definen las funciones de movimiento, daño, salud, animaciones y demás cosas que comparten todos los enemigos, luego se extiende esta clase para crear diferentes tipos de enemigos con distintas animaciones y stats
"""
class Enemy(pygame.sprite.Sprite):
    PosX: float
    PosY: float
    animSpeed: float
    characterfile = str("")
    """
        ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
        ⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
        ⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
        ⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
        ⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
        ⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
        ⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
        ⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
        ⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
        ⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
        ⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
        ⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
        ⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
        ⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
        ⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀
        Enemies es un atributo de clase donde se guardaran todos los enemigos
    """
    Enemies = []
    def __init__(self,characterfile,Posx=float(0),Posy=float(0),animSpeed=1,MaxHealth=100,Damage=10):
        self.characterfile = characterfile + ".json"
        self.sheet = AsepriteSheet(self.characterfile)
        super().__init__()
        self.anim = self.sheet.get_animation("Idle")
        self.anim.update(0)
        self.ismoving = False
        self.PosX = Posx
        self.PosY = Posy
        self.frame = self.anim.current_frame()
        self.animSpeed = animSpeed
        self.__MaxHealth__ = MaxHealth
        self.health = MaxHealth
        self.Damage = Damage
        self.switchanime = True
        self.shade = AsepriteSheet("assets/images/Shade.json")
        self.height = 0 
        self.vspeed = 0
        self.is_attacking = False
        self.stoppedattacking = True
        self.last_dirx = 1
        self.mirror = False
        self.shadeanim = self.shade.get_animation("Idle", flip_x=self.mirror, loop=True)
        self.shadeframe = self.shadeanim.current_frame()
        self.punch_cooldown = 0
        self.isDead = False
        self.deadAnimTimer = 0
        self.isDamaged = False
        self.isDamagedTimer = 0
        
        
        Enemy.Enemies.append(self)
    def getMaxHealth(self):
        return self.__MaxHealth__
    def move(self,dx,dy):
        self.PosX += dx
        self.PosY += dy
    def damage(self, amount):
        self.isDamaged = True
        self.isDamagedTimer = 0.5
        if self.isDead == False:
            self.health -= amount
            if self.health < 0:
                self.health = 0
    def process(self):
        """
        ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
        ⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
        ⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
        ⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
        ⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
        ⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
        ⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
        ⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
        ⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
        ⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
        ⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
        ⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
        ⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
        ⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
        ⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀
        Esta función es la que se encarga de procesar el comportamiento del enemigo, 
        aquí se pueden agregar las diferentes formas de moverse, atacar, recibir daño, 
        morir, etc. dependiendo del tipo de enemigo que se quiera crear. 
        Es importante que cada tipo de enemigo tenga su propia implementación de esta función 
        para que puedan tener comportamientos únicos y variados.
        """
        raise NotImplementedError("La función process debe ser implementada por cada tipo de enemigo específico.")
    def died(self):
        """
        ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
        ⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
        ⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
        ⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
        ⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
        ⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
        ⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
        ⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
        ⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
        ⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
        ⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
        ⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
        ⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
        ⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
        ⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀
        Esta función se llama cuando la salud del enemigo llega a 0, aquí se pueden agregar las diferentes formas de morir, 
        como animaciones de muerte, efectos de sonido, drops de objetos, etc. dependiendo del tipo de enemigo que se quiera crear. 
        Es importante que cada tipo de enemigo tenga su propia implementación de esta función para que puedan tener muertes únicas y variadas.
        """
        raise NotImplementedError("La función died debe ser implementada por cada tipo de enemigo específico.")
        
"""
    ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀

    Clase soldado, extiende enemigo este sigue al jugador y ataca con un golpe de puño, tiene menos vida que el jugador pero es mas rapido, no tiene animacion de salto ni nada por el estilo, solo caminar, atacar y estar idle
"""
class Soildier(Enemy):

    def __init__(self,Posx=0,Posy=0):
        global jt
        super().__init__("assets/images/characters/enemy/Soldier",Posx,Posy, 64, 75, 10+jt)
        self.vspeed = -100
        self.height = 256
    def process(self, dt, player: Player):
        if player.isDead == False:
            self.punch_cooldown = max(0, self.punch_cooldown - dt)
            # Seguir Jugador
            dx = player.PosX - self.PosX
            dy = player.PosY - self.PosY
            dist = (dx**2 + dy**2)**0.5
            if dist > 0:
                # Direccion
                dx /= dist
                dy /= dist
                speed = 30  # soldier speed
                self.move(dx * speed * dt, dy * speed * dt)
                self.ismoving = True
                if dx > 0:
                    self.mirror = False
                    self.last_dirx = 1
                elif dx < 0:
                    self.mirror = True
                    self.last_dirx = -1
            else:
                self.ismoving = False
        else:
            dist = 256
        
        if self.isDamagedTimer > 0:
            self.isDamagedTimer -= dt
            self.move(dt*50*self.last_dirx*-1,0)
        if self.isDamagedTimer <= 0:
            self.isDamaged = False

        # Detecta si el jugador está lo suficientemente cerca para atacar
        if dist < 50 and not self.is_attacking and self.punch_cooldown <= 0 and player.isDamaged == False and self.isDamaged == False:  # Distancia de ataque
            pygame.mixer.Sound("assets/sounds/swing_punch_h.wav")
            self.anim = self.sheet.get_animation("Punch", flip_x=self.mirror, loop=False)
            self.is_attacking = True
            self.ismoving = False
        
        # Aniumaciones
        if self.is_attacking and player.isDamaged == False:
            if self.anim.finished:
                # Haz daño
                if abs(self.height - player.height) <= 20:
                    if player.is_Attacking  == False:
                        pygame.mixer.Sound("assets/sounds/hit_punch_l.wav").play()
                        player.damage(self.Damage)
                self.is_attacking = False
                self.switchanime = True
                self.is_attacking = False
                self.punch_cooldown = 3.0
        elif self.ismoving:
            if self.switchanime:
                self.anim = self.sheet.get_animation("Walk", flip_x=self.mirror)
                self.switchanime = False
        else:
            if self.switchanime:
                self.anim = self.sheet.get_animation("Idle", flip_x=self.mirror)
                self.switchanime = False
        
        # Gravedad
        self.vspeed -= 9.81 * 10 * dt
        self.height += self.vspeed * dt
        if self.height < 0:
            self.height = 0
            self.vspeed = 0    
        """
        ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
        ⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
        ⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
        ⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
        ⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
        ⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
        ⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
        ⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
        ⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
        ⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
        ⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
        ⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
        ⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
        ⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
        ⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀
        Clase Jefe, Una clase de abstraccion que servira para definir los movimientos del jefe
        """
class Boss(Enemy):
    def __init__(self,bossSheet,Posx=0,Posy=0,Health=255,Damage=25):

        super().__init__(bossSheet,Posx,Posy, 64, Health, Damage)
    @abstractmethod
    def BossProcess(self, dt, player: Player):
        pass
    @abstractmethod
    def BossProcessAlt(self, dt, player: Player):
        pass
    @abstractmethod
    def OnDefeat(self, dt, player: Player):
        pass

class Car(Enemy):
    def __init__(self,Posx=0,Posy=0,Health=pow(2,16),Damage=50):
        self.moveVertial = True
        self.CDTIMER = 0
        super().__init__("assets/images/characters/enemy/spear",Posx,Posy, 64, Health, Damage)
    def process(self, dt, player: Player):
        self.is_attacking = True
        
        if player.isDead == False:
            self.punch_cooldown = max(0, self.punch_cooldown - dt)
            # Seguir Jugador
            dx = player.PosX - self.PosX
            dy = player.PosY - self.PosY
            dist = (dx**2 + dy**2)**0.5
        else:
            dist = 256

        
        self.move(0,150*dt)
        if self.switchanime == True:
            self.anim = self.sheet.get_animation("Idle", flip_x=True)
            self.switchanime = False
        if(self.PosY >240):
            Enemy.Enemies.remove(self)
        
        if self.is_attacking and player.isDamaged == False and self.CDTIMER < 1 and dist <= 25 and self.height == player.height:
            # Haz daño
            if abs(self.height - player.height) <= 1:
                if player.is_Attacking  == False:
                    pygame.mixer.Sound("assets/sounds/hit_punch_l.wav").play()
                    player.damage(self.Damage)
                    self.CDTIMER = 5
        if self.CDTIMER > 0:
            self.CDTIMER -= dt
"""
        ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
        ⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
        ⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
        ⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
        ⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
        ⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
        ⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
        ⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
        ⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
        ⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
        ⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
        ⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
        ⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
        ⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
        ⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀
       Uso de la absctraccion en una clase
"""
class Exterminator(Boss):
    
    

    def __init__(self,PosX,PosY,height):
        self.mechaDialoguedead = True
        self.isCharging = False
        self.chargeTimer = 0
        self.ischargingtimer = 0
        self.chargeCoolDown = 10
        self.mechaDialoguedeadCd = 0
        self.jumpTimer = 12
        pygame.mixer.Sound("assets/sounds/mch_crush.wav").play()
        super().__init__("assets/images/characters/enemy/metallix",PosX,PosY,2560,50)
    def BossProcess(self, dt, player: Player):
        if self.jumpTimer > 0:
            self.jumpTimer -= dt 
        if self.jumpTimer <= 0:
            self.vspeed += 150
            pygame.mixer.Sound("assets/sounds/mch_power.wav").play()
            pygame.mixer.Sound("assets/sounds/mch_shoot.wav").play()
            for _ in range(3):
                blst = Projectile(self.PosX,self.PosY,player.PosX + random.randint(-10,10),player.PosY + random.randint(-10,10))
                Enemy.Enemies.append(blst)
            self.jumpTimer = 12
        if self.punch_cooldown > 0:
            self.punch_cooldown = max(0, self.punch_cooldown - dt)
        if player.isDead == False:
            # Seguir Jugador
            dx = player.PosX - self.PosX
            dy = player.PosY - self.PosY
            dist = (dx**2 + dy**2)**0.5
            if dist > 0:
                # Direccion
                dx /= dist
                dy /= dist
                if self.isCharging ==True:
                    speed = 90  # soldier speed
                    if self.switchanime == True:
                        self.anim = self.sheet.get_animation("Charge Foward", flip_x=self.mirror, loop=False)
                        pygame.mixer.Sound("assets/sounds/mch_die.wav").play()
                        self.switchanime = False
                    # self.is_attacking = True
                else:
                    speed = 30
                self.move(dx * speed * dt, dy * speed * dt)
                self.ismoving = True
                if dx > 0:
                    self.mirror = False
                    self.last_dirx = 1
                elif dx < 0:
                    self.mirror = True
                    self.last_dirx = -1
            else:
                self.ismoving = False
        else:
            dist = 256
        if player.isDead and self.mechaDialoguedeadCd <= 0:
            mt = random.randint(1,2)
            if mt == 1:
                pygame.mixer.Sound("assets/sounds/mch_laugh1.wav").play()
            if mt == 2:
                pygame.mixer.Sound("assets/sounds/mch_best.wav").play()
            self.mechaDialoguedeadCd = 6

            
        if self.mechaDialoguedeadCd > 0:
            self.mechaDialoguedeadCd -= dt
        if self.chargeCoolDown > 0:
            self.Damage = 37
            self.chargeCoolDown -= dt
        if self.chargeCoolDown <= 0:
            self.isCharging = True
            self.Damage = 80
            self.chargeTimer += dt
        if self.chargeTimer >= 5:
            self.isCharging = False
            self.chargeCoolDown = 10
            self.chargeTimer = 0
            self.switchanime = True
        
        if self.isDamagedTimer > 0:
            self.isDamagedTimer -= dt
            self.move(dt*150*self.last_dirx*-1,0)
        if self.isDamagedTimer <= 0:
            self.isDamaged = False

        # Detecta si el jugador está lo suficientemente cerca para atacar
        if dist < 50 and not self.is_attacking and self.punch_cooldown <= 0 and player.isDamaged == False and self.isDamaged == False:  # Distancia de ataque
            pygame.mixer.Sound("assets/sounds/swing_punch_h.wav").play()
            pygame.mixer.Sound("assets/sounds/mch_swign.wav").play()
            self.anim = self.sheet.get_animation("Punch", flip_x=self.mirror, loop=False)
            self.animSpeed = 250
            self.is_attacking = True
            self.ismoving = False
        
        # Aniumaciones
        if self.is_attacking and player.isDamaged == False:
            if self.anim.finished and self.isCharging == False:
                # Haz daño
                if abs(self.height - player.height) <= 20:
                    if player.is_Attacking  == False:
                        pygame.mixer.Sound("assets/sounds/hit_punch_l.wav").play()
                        player.damage(self.Damage)
                self.is_attacking = False
                self.switchanime = True
                self.is_attacking = False
                self.punch_cooldown = 1.5
        elif self.ismoving:
            if self.switchanime:
                self.anim = self.sheet.get_animation("Walk", flip_x=self.mirror)
                self.animSpeed = 120
                self.switchanime = False
        else:
            if self.switchanime:
                self.anim = self.sheet.get_animation("Idle", flip_x=self.mirror)
                self.animSpeed = 120
                self.switchanime = False
        
        # Gravedad
        self.vspeed -= 9.81 * 10 * dt
        self.height += self.vspeed * dt
        if self.height < 0:
            self.height = 0
            self.vspeed = 0    

        # Detecta si el jugador está lo suficientemente cerca para atacar
        if dist < 50 and not self.is_attacking and self.punch_cooldown <= 0 and player.isDamaged == False and self.isDamaged == False:  # Distancia de ataque
            pygame.mixer.Sound("assets/sounds/mch_swign.wav").play()
            pygame.mixer.Sound("assets/sounds/swing_punch_h.wav").play()
            self.anim = self.sheet.get_animation("Punch", flip_x=self.mirror, loop=False)
            self.animSpeed = 120
            self.is_attacking = True
            self.ismoving = False
        if self.isCharging == True and self.isDamaged == False and self.punch_cooldown <= 0 and dist < 50 and player.isDamaged == False and self.isDamaged == False:

            self.is_attacking = True
            self.punch_cooldown = 3
        
        # Aniumaciones
        if self.is_attacking and player.isDamaged == False:
            if self.anim.finished:
                # Haz daño
                if abs(self.height - player.height) <= 20:
                    if player.is_Attacking  == False:
                        pygame.mixer.Sound("assets/sounds/hit_punch_l.wav").play()
                        player.damage(self.Damage)
                self.is_attacking = False
                self.switchanime = True
                self.is_attacking = False
                self.punch_cooldown = 1.5
        elif self.ismoving:
            if self.switchanime:
                self.anim = self.sheet.get_animation("Walk", flip_x=self.mirror)
                self.switchanime = False
        
        else:
            if self.switchanime:
                self.anim = self.sheet.get_animation("Idle", flip_x=self.mirror)
                self.switchanime = False
        
        # Gravedad
        self.vspeed -= 9.81 * 10 * dt
        self.height += self.vspeed * dt
        if self.height < 0:
            self.height = 0
            self.vspeed = 0    
        return super().BossProcess(dt, player)
    def BossProcessAlt(self, dt, player: Player):
        return super().BossProcessAlt(dt, player)
    def process(self, dt, player: Player):
        
        self.BossProcess(dt, player)
    def damage(self, amount):
        
        rnd = random.randint(1,3)
        if rnd == 1:
            pygame.mixer.Sound("assets/sounds/mch_ouch1.wav").play()
        if rnd == 2:
            pygame.mixer.Sound("assets/sounds/mch_ouch2.wav").play()
        if rnd == 3:
            pygame.mixer.Sound("assets/sounds/mch_ouch3.wav").play() 
        # pygame.mixer.Sound("assets/sounds/mch_swign.wav").play()
        return super().damage(amount)

class Projectile(Enemy):
    def __init__(self,PosX,PosY,ToX,ToY):
        self.tox = ToX
        self.toy = ToY
        super().__init__("assets/images/characters/enemy/projectile",PosX,PosY,64,pow(2,16),25)
    def process(self, dt, player: Player):    
         # Seguir Jugador
            
            dx = self.tox - self.PosX
            dy = self.toy - self.PosY
            dist = (dx**2 + dy**2)**0.5
            plrdx = self.tox - player.PosX
            plrdy = self.toy - player.PosY
            plrdst = (plrdx**2 + plrdy**2)**0.5
            if dist > 0:
                # Direccion
                dx /= dist
                dy /= dist

                speed = 90 

                self.move(dx * speed * dt, dy * speed * dt)
                self.ismoving = True
                if dx > 0:
                    self.mirror = False
                    self.last_dirx = 1
                elif dx < 0:
                    self.mirror = True
                    self.last_dirx = -1
            else:
                self.ismoving = False
            if plrdst < 15:
                self.is_attacking = True
            else:
                self.is_attacking = False

            if dx > 0:
                self.tox += speed*dt
            else:
                self.tox -= speed*dt

            if dy > 0:
                self.toy += speed*dt
            else:
                self.toy -= speed*dt

            

            if self.is_attacking and player.isDamaged == False and plrdst < 15:
                pygame.mixer.Sound("assets/sounds/blast_impact.wav").play()
                player.damage(self.Damage)
                self.remove()
class Player(pygame.sprite.Sprite):
    PosX = float(0)
    PosY = float(0)
    animSpeed = float(0)
    characterfile = str("")
    deadAnimTimer: float
    def __init__(self,characterfile,Posx=0,Posy=0,animSpeed=1):
        self.Health = 100
        """
        ⠀⠀⠀⠀⠀⠀⣀⡠⠄⠒⠠⢄⠀⣀⠤⠒⠂⠤⣀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣠⠤⠐⠒⠤⡀⢀⡠⠔⠂⠠⢄⣀⠀⠀⠀⠀⠀⠀
        ⠀⠀⠀⠀⣠⠞⠂⢀⣀⣀⠀⠀⠉⠁⠀⣀⣀⣀⠀⠑⣤⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⠋⠀⣀⣀⣀⠀⠈⠉⠀⢀⣀⣀⠀⠈⠲⡀⠀⠀⠀⠀
        ⠀⠀⠀⣸⡏⠀⣴⢋⠤⢌⠙⠆⠀⢠⠎⢁⠤⠍⢧⠀⠀⣷⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡿⠁⢠⡞⡡⠤⡉⠳⠀⠀⡴⠉⡠⠬⡹⡄⠀⢸⡄⠀⠀⠀
        ⠀⠀⢀⣽⡁⠀⣿⡀⢀⡘⡄⡇⠀⢸⢢⠇⢀⢢⣺⠀⠀⣿⡄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣨⣇⠀⢸⣏⠀⡐⢣⢸⠀⠀⡗⡜⢀⠐⣄⣧⠀⢸⣇⠀⠀⠀
        ⠀⣰⠉⠙⠷⠀⢛⣟⣦⣄⣣⡇⠀⠘⣎⣰⣤⣾⡿⠁⠴⠋⠈⠱⡀⠀⠀⠀⠀⠀⠀⠀⠀⢀⡎⠉⠻⠆⠈⣿⣳⣤⣙⣼⠂⠀⢻⣁⣦⣼⣿⠇⠠⠞⠁⠙⣆⠀
        ⣺⠁⠀⣠⠒⠶⣄⠉⠓⢚⣣⡠⠤⢤⣈⡓⠛⠋⢠⠖⠲⢤⡀⠀⢷⠀⠀⠀⠀⠀⠀⠀⢐⡟⠀⢀⠔⠲⢦⡈⠑⠛⣋⣡⠤⠤⣄⣙⠚⠛⢁⡴⠒⠦⣄⠀⠨⡆
        ⣽⠀⢸⠄⠣⡐⢹⠀⡤⠏⢁⢁⢀⠣⢄⠉⢦⡀⢹⡁⠜⡉⣗⠀⢺⡅⡀⠀⠀⠀⠀⠀⢸⡇⠀⡗⠘⢄⢈⡇⢠⠖⠉⡀⣀⠠⠄⡈⠳⣄⠈⣟⠠⢈⢸⠀⠀⣿
        ⠹⣄⠸⣷⣤⣧⠞⣾⢁⠐⢀⠀⠠⠄⣀⠑⠄⢱⡸⣧⣵⣶⡟⢠⡟⠁⠀⠀⠀⠄⠀⠀⠈⢷⡀⢿⣦⣾⡼⢳⡏⡠⠁⡀⠠⠠⢄⠈⠢⠈⣆⢿⣤⢶⣾⠃⣼⠃
        ⠀⡸⢷⠈⠉⠉⢸⡟⣆⠀⢂⠌⣁⠒⡈⠢⢈⣾⣧⠈⠉⠉⢴⢏⡀⠀⠁⠐⠈⡀⠀⠀⠀⢆⠿⡆⠉⡉⠁⣾⣳⠀⡀⠆⡑⠄⢂⠙⠄⣱⣿⠀⠉⠉⠡⡾⡅⠀
        ⠐⡇⠀⠀⠀⠀⠘⣿⡞⣦⣅⣂⣄⣂⣰⣵⣻⣽⠏⠀⠀⠀⠀⢰⡆⠀⠀⠀⠀⠀⠀⠂⠀⢺⠀⠀⠁⠀⠀⢻⣷⢳⣴⣈⣐⣈⣄⣮⣞⣯⡿⠂⠀⠀⠀⠀⣸⠀
        ⠀⠘⢄⠀⠀⠀⠀⠈⠻⠶⣝⣮⣳⣭⣳⣧⠟⠋⠀⠀⠀⠀⣠⠟⠀⠀⠐⠀⠀⠁⠀⠈⠀⠀⠣⡀⠀⠀⠀⠀⠛⢷⢮⣽⣭⣻⣜⣷⠾⠛⠁⠀⠀⠀⠀⡼⠃⠀
        ⠀⠀⠈⡗⢠⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠁⠀⠀⠀⠀⡠⢾⡏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⡆⠀⠀⠀⠀⠀⠈⠀⠂⡀⠀⠈⠀⠀⠀⠀⢀⠴⣟⠁⠀⠀
        ⠀⠀⠀⢸⠏⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠙⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠨⡷⠁⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⠢⠀⠀⠀⠈⢻⠇⠀⠀⠀
        ⠀⠀⠀⢸⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⡅⠀⠀⠀
        ⠀⠀⠀⢽⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣾⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢨⡇⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢰⡇⠀⠀⠀
        MaxHealth y MaxStamina son funciones privadas para evitar que se puedan modificar desde fuera de la clase, 
        ya que el jugador no debería poder aumentar su salud o stamina de forma infinita, si se quisiera implementar 
        una mecánica de aumento de stats se podría hacer a través de objetos o habilidades
        que modifiquen estas funciones de forma controlada Por medio de encapsulamiento
        """
        self.__MaxHealth__ = 100
        self.Stamina = 250
        self.__MaxStamina__ = 250
        self.characterfile = characterfile + ".json"
        self.sheet = AsepriteSheet(self.characterfile)
        super().__init__()
        self.anim = self.sheet.get_animation("Idle", flip_x=True)
        self.anim.update(0)
        self.ismoving = False
        self.PosX = Posx
        self.PosY = Posy
        self.frame = self.anim.current_frame()
        self.animSpeed = animSpeed
        self.height = 0 # Reklativo a la PosY, para la mecanica de los saltos
        self.is_jumping = False
        self.is_Attacking = False
        self.attackended = True
        self.vspeed = 0
        self.canJump = True
        self.shade = AsepriteSheet("assets/images/Shade.json")
        self.shadeanim = self.shade.get_animation("Idle", flip_x=True, loop=True)
        self.shadeframe = self.shadeanim.current_frame()
        self.switchanime = True
        self.last_dirx = 1
        self.mirror = False
        self.attack_finish_timer = 0
        self.lives = 3
        self.isDead = False
        self.deadAnimTimer = 0
        self.isDamaged = False
        self.isDamagedTimer = 0
        self.isHealing = False
    def getMaxHealth(self):
        return self.__MaxHealth__
    def getMaxStamina(self):
        return self.__MaxStamina__
    def heal(self,amount):
        self.Health += amount
        if self.Health > self.__MaxHealth__:
            self.Health = self.__MaxHealth__
    def damage(self,amount):
        self.isDamaged = True
        self.anim = self.sheet.get_animation("Damaged", flip_x=self.mirror, loop=False)
        self.isDamagedTimer = 0.5
        rndsnd = random.randint(1,4)
        if rndsnd == 2:
            pygame.mixer.Sound("assets/sounds/meow_hurt1.wav").play()
        if rndsnd == 3:
            pygame.mixer.Sound("assets/sounds/meow_hurt2.wav").play()
        if rndsnd == 4:
            pygame.mixer.Sound("assets/sounds/meow_hurt3.wav").play()
        if self.isDead == False:
            self.Health -= amount
            if self.Health < 0:
                self.Health = 0
    def move(self,dx,dy):
        global total_walked
        self.PosX += dx
        self.PosY += dy
        total_walked += abs(dx)
    def use_stamina(self,amount):
        self.Stamina -= amount
        if self.Stamina < 0:
            self.Stamina = 0
    def process(self, dt, gameAxis,render_surface=None):
        global jt
          # 1 para derecha, -1 para izquierda
        
        keys = pygame.key.get_pressed()
        keysp = pygame.key.get_just_pressed()
        keysr = pygame.key.get_just_released()
        """
        if render_surface:
            render_surface.blit(self.shadeframe, (self.PosX - camera_x, self.PosY - camera_y + 48))
        """
        if keys[pygame.K_UP]:
            gameAxis.y = -1
        elif keys[pygame.K_DOWN]:
            gameAxis.y = 1
        elif keys[pygame.K_UP] and keys[pygame.K_DOWN]:
            gameAxis.y = 0
        else:
            gameAxis.y = 0

        if keys[pygame.K_LEFT]: 
            gameAxis.x = -1
        elif keys[pygame.K_RIGHT]:
            gameAxis.x = 1
        elif keys[pygame.K_LEFT] and keys[pygame.K_RIGHT]:
            gameAxis.x = 0
        else:
            gameAxis.x = 0
            
        if self.isDamagedTimer > 0:
            self.move(dt*50*self.last_dirx*-1,0)
            self.isDamagedTimer -= dt
            print(self.isDamagedTimer)
        if self.isDamagedTimer <= 0:
            self.isDamaged = False

        # print(f"{gameAxis.x}, {gameAxis.y}")

        if keysp[pygame.K_UP] or keysp[pygame.K_DOWN] or keysp[pygame.K_LEFT] or keysp[pygame.K_RIGHT]:
            self.switchanime = True
        elif keysr[pygame.K_UP] or keysr[pygame.K_DOWN] or keysr[pygame.K_LEFT] or keysr[pygame.K_RIGHT]:
            self.switchanime = True  
    
        """
        if marcus.height > 0:
            marcus.height -= 200 * dt  # velocidad de caída
            if marcus.height < 0:
                marcus.height = 0
                marcus.is_jumping = False
                switchanime = True
        """
        self.vspeed -= 9.81*10 * dt  # gravedad
        self.height += self.vspeed * dt

        if self.height < 0:
            self.height = 0
            self.vspeed = 0
            self.is_jumping = False
            self.canJump = True
        if self.deadAnimTimer <= 0 and self.isDead == True and self.lives > 0:
            self.height = 128
            self.Health = 100  
            self.Stamina = 250
            self.isDead = False
            self.anim = self.sheet.get_animation("Idle", flip_x=self.mirror)
        if self.Health <= 0 and self.isDead == False:
            
            self.lives -= 1
            self.vspeed += 50 # impulso hacia arriba al morir
            self.anim = self.sheet.get_animation("Damaged", flip_x=self.mirror)
            self.deadAnimTimer = 5.0  # tiempo que la animación de muerte estará activa
            self.isDead = True
            self.Health += 0.0001 # Previene que el jugador entre en un bucle de muerte
         # if marcus.is_jumping and marcus.vspeed > 0.9:  # umbral para cambiar a animación de salto solo al subir:
        if keysp[pygame.K_z]:
            if self.canJump:
                self.is_jumping = True
                self.vspeed += 100  # altura inicial del salto
                self.canJump = False    
        # print(f"Jumping: {self.is_jumping} | Height: {self.height:.1f} | VSpeed: {self.vspeed:.1f} | Is Attacking: {self.is_Attacking}")
        if keysp[pygame.K_x]:
            # print("Attack Button Pressed")
            if self.is_Attacking == False and self.isDead == False and self.isHealing == False:
                pygame.mixer.Sound("assets/sounds/swing_punch_h.wav").play()
                self.Attack()
                self.anim =self.sheet.get_animation("Punch Right", flip_x=self.mirror, loop=False)
                self.is_Attacking = True
                if self.attack_finish_timer == 0:
                    self.attack_finish_timer = 0.25
        if keys[pygame.K_c]:
            if self.isDamaged == False and self.is_Attacking == False:
                self.animSpeed = 64 + (plrspd * dt * 10)
                self.anim = self.sheet.get_animation("Heal or Magic", flip_x=self.mirror, loop=True)
                self.isHealing = True
                self.switchanime = False
                self.heal(5*dt*jt)
        if keysr[pygame.K_c]:
            self.anim = self.sheet.get_animation("Idle", flip_x=self.mirror, loop=True)
            self.isHealing = False
            self.switchanime = True

        if self.attack_finish_timer > 0:
            self.switchanime = False
            # print(f"Attack Timer: {self.attack_finish_timer:.2f}")
            self.attack_finish_timer -= dt
        if self.attack_finish_timer <= 0:
            self.attackended = True
            self.is_Attacking = False
            self.attack_finish_timer = 0
            # print("Attack Ended")

        if gameAxis.x != 0 or gameAxis.y != 0:
            self.ismoving = True
            self.animSpeed = 64 + (plrspd * dt * 10)
        elif self.is_Attacking == True:
            self.animSpeed = 16 + (plrspd * dt * 10)
        else:
            self.ismoving = False
            self.animSpeed = 64 + (plrspd * dt * 10)

        # print(f"Posx : {marcus.PosX} | PosY : {marcus.PosY}")

        if self.is_Attacking == False and self.ismoving == True and self.isDead == False and self.isDamaged == False and self.isHealing == False:
            if self.PosY < 80:
                self.move(gameAxis.x * plrspd * dt, 1*self.PosY*0.02)
            elif self.PosY > 175:
                self.move(gameAxis.x * plrspd * dt, 1*self.PosY*-0.001)
            elif self.PosX < 0-16:
                self.move(1*self.PosX*-0.2, gameAxis.y * plrspd * dt)
            elif self.PosX > WORLD_WIDTH - 64:
                self.move(-1*64*0.1, gameAxis.y * plrspd * dt)
            else:
                self.move(gameAxis.x * plrspd * dt, gameAxis.y * plrspd * dt)

        if gameAxis.x != 0:
            self.last_dirx = gameAxis.x

        if self.last_dirx == 1:
            self.mirror = False

        if self.last_dirx == -1:
            self.mirror = True

        if self.ismoving:
            """
            if marcus.is_jumping == True and switchanime == True:
                marcus.anim = marcus.sheet.get_animation("Jump" , flip_x=mirrorMarcus, loop=False)
                switchanime = False
            """
            if self.switchanime == True:
                self.anim = self.sheet.get_animation("Walk", flip_x=self.mirror)
                self.switchanime = False
        else:
            if self.switchanime == True:
                self.anim = self.sheet.get_animation("Idle", flip_x=self.mirror)
                self.switchanime = False
        if self.deadAnimTimer > 0:
            # print(self.deadAnimTimer)
            self.deadAnimTimer -= dt  # esperar mientras se reproduce la animación
        
    def died(self):
        print("LA FUNCION DE MUERTE ESTA DEPRECADA")
        self.vspeed += 50 # impulso hacia arriba al morir
        self.anim = self.sheet.get_animation("Damaged", flip_x=self.mirror)
        self.deadAnimTimer = 5.0  # tiempo que la animación de muerte estará activa
        

    def Attack(self):
        global jt
        for enemy in Enemy.Enemies:
            dx = marcus.PosX - enemy.PosX
            dy = marcus.PosY - enemy.PosY
            dist = (dx**2 + dy**2)**0.5
            if dist < 50 and abs(marcus.height - enemy.height) <= 20 and enemy.isDamaged == False:  # attack range
                pygame.mixer.Sound("assets/sounds/hit_punch_l.wav").play()
                enemy.damage(25+jt)  # player damage
class Axis:
    def __init__(self, horizontal=0, vertical=0):
        self.x = horizontal
        self.y = vertical
TARGET_FPS = chosen_refresh if chosen_refresh else 60
'''
ANIMACIONES DE MARCUS:
Idle
Punch Right
Punch Left
Heal or Magic
Walk
Jump
Damaged
'''
camera_x, camera_y = 0.0, 0.0
Scrollamount = 0.0  
pygame.mixer.music.load("assets/music/bgm/STAGE1.mid")
pygame.mixer.music.play(9999)
bg = pygame.image.load("assets/images/bg/bg_sky.png").convert_alpha()
bg2 = pygame.image.load("assets/images/bg/Stage1.png").convert_alpha()
bg3 = pygame.image.load("assets/images/bg/STAGE1PARALLAX.png").convert_alpha()
marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI.png").convert_alpha()
gameoverSprite = pygame.image.load("assets/images/screens/gameover.png").convert_alpha()
winScreenSprite = pygame.image.load("assets/images/screens/theend.png").convert_alpha()
# Mundo basado en el tamaño del Stage1
WORLD_WIDTH, WORLD_HEIGHT = bg2.get_width(), bg2.get_height()

# Jugador
marcus = Player("assets/images/characters/playable/marcus",96,80, 64)
# marcus = Player("assets/images/characters/playable/marcus",WORLD_WIDTH - 128,80, 64)
# --- Actualizar cámara para que siga al jugador ---
# Objetivo: centrar al jugador en X dentro del diseño, con límites del mundo
marcus.animSpeed = 6
ismoving = False
running = True
plrspd = 60
gameAxis = Axis(0,0)

enemies = []
total_walked = 0
target_cam_x = marcus.PosX - (DESIGN_WIDTH // 2)
debug = False
gmvrmusp = False
gameover = False
bossMusicP = False
gameoverTimer = 0
isOnBoss = False
bossSpawned = False
jt = 1
spearstimer = 7
winScreen = False
winScreenMusPlayed = False
while running:

    
    
    keysp = pygame.key.get_just_pressed()
    if keysp[pygame.K_F3]:
        print("DEBUG ENABLED")
        debug = not debug

    # Tiempo delta
    entities = []
    dt = clock.tick(TARGET_FPS) / 1000  # dt en segundos
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
    # --- Actualizar cámara para que siga al jugador ---
    # Objetivo: centrar al jugador en X dentro del diseño, con límites del mundo   
    target_cam_x = marcus.PosX - (DESIGN_WIDTH // 2)
    # Limitar cámara a los bordes del mundo (asumiendo parallax simple base en bg2)
    max_cam_x = max(0, WORLD_WIDTH - DESIGN_WIDTH)
    camera_x = max(0, min(target_cam_x, max_cam_x))
    Scrollamount = camera_x  # variable solicitada para desplazar otros elementos
    render_surface.fill((20, 20, 30))
    # --- Dibujar fondos desplazados por la cámara ---
    # Fondo lejano (bg) puede moverse más lento para parallax sutil
    parallax = 0.5
    bg_offset_x = int(-camera_x * parallax)
    #de momento bg se queda estatico
    #render_surface.blit(bg, (bg_offset_x, 0))
    render_surface.blit(bg, (0, 0))
    render_surface.blit(bg3, (bg_offset_x, -64))
    # Capa principal del escenario se mueve 1:1 con la cámara
    render_surface.blit(bg2, (-int(camera_x), 0))
    # Dibujar jugador compensando la cámara (mundo -> pantalla)
    """
    render_surface.blit(marcus.shadeframe, (marcus.PosX - camera_x, marcus.PosY - camera_y + 48))
    render_surface.blit(marcus.frame, (marcus.PosX - camera_x, marcus.PosY - camera_y - marcus.height))
    """
    if winScreen == False:
        marcus.process(dt, gameAxis, render_surface)
    for enemy in Enemy.Enemies[:]:  # Copiar para remover durante iteración
        enemy.process(dt, marcus)
        if enemy.health <= 0 or enemy.PosX < 0:
            Enemy.Enemies.remove(enemy)
    # Colision de ataque del jugador
    if marcus.is_Attacking and marcus.isDead == False and marcus.attackended == False:
        marcus.Attack()
    if total_walked >= 320 and jt == 1 and isOnBoss == False:
        print("Se han caminado 320 unidades, generando nuevos enemigos...")
        num_soldiers = random.randint(2, 4)
        for _ in range(num_soldiers):
            x = random.randint(0, WORLD_WIDTH - 64)
            y = 80  # or some height
            soldier = Soildier(marcus.PosX + random.randint(-160, 160), random.randint(80,175))
            soldier.height = WORLD_HEIGHT +64
            Enemy.Enemies.append(soldier) 
            entities.append(soldier)  # para renderizar por orden de Z
        total_walked = 0
        jt += 1
    elif total_walked >= 320 and jt >=2 and isOnBoss == False:
        # print(jt)
        print("Se han caminado 320 unidades, generando nuevos enemigos...")
        num_soldiers = random.randint(1,6)
        
        for _ in range(num_soldiers):
            x = random.randint(0, WORLD_WIDTH - 64)
            y = 80  # or some height
            soldier = Soildier(marcus.PosX + random.randint(-160, 160), random.randint(80,175))
            soldier.height = WORLD_HEIGHT +64
            Enemy.Enemies.append(soldier) 
            entities.append(soldier)  # para renderizar por orden de Z
        total_walked = 0
        jt += 1
    if isOnBoss == True:
        if bossSpawned == False:
            pygame.mixer.music.stop()
            pygame.mixer.music.load("assets/music/bgm/BOSS_METALLIX.ogg")
            pygame.mixer.music.play(pow(2,16))
            metallix = Exterminator(marcus.PosX +128, marcus.PosY,0)
            entities.append(metallix)
            bossSpawned = True
        if metallix.health <= 0:
                winScreen = True
    
    if marcus.PosX > 640 and spearstimer < 0 and isOnBoss == False:
        num_cars = random.randint(2,10)
        for _ in range(num_cars):
            cary = 0
            car = Car(marcus.PosX + random.randint(-320, 320), 80-64, pow(2,16),int(32+jt/2))
            Enemy.Enemies.append(car)
            entities.append(car)
        
        spearstimer = 10

    spearstimer -= dt
    # print(f"Player Pos: ({marcus.PosX:.1f}, {marcus.PosY:.1f}) | Camera X: {camera_x:.1f} | Scrollamount: {Scrollamount:.1f} | Enemies: {len(enemies)}")
    # print(f"Total Walked: {total_walked:.1f}")
    # PAra renderizar por orden de Z
    for enemy in Enemy.Enemies:
        entities.append(enemy)
    entities.insert(int(marcus.PosY), marcus) 
    entities.sort(key=lambda e: e.PosY)  # Ordenar por PosY para renderizar de atrás hacia adelante
    for i, entity in enumerate(entities):
        render_surface.blit(entity.shadeframe, (entity.PosX - camera_x, entity.PosY - camera_y + 48))
    for i, entity in enumerate(entities):
        render_surface.blit(entity.frame, (entity.PosX - camera_x, entity.PosY - camera_y - entity.height))
    # print(entities)
    # UI Health Bar
    # render_surface.blit(marcus_ui, (10, 10))
    bar_width = 100
    bar_height = 8
    bar_x = 10
    bar_y = 48
    # Red background
    pygame.draw.rect(render_surface, (255, 255, 255), (bar_x-1, bar_y-1, bar_width+1, bar_height+1))
    pygame.draw.rect(render_surface, (255, 0, 0), (bar_x, bar_y, bar_width, bar_height))
    # Yellow bar
    health_ratio = marcus.Health / marcus.getMaxHealth()
    pygame.draw.rect(render_surface, (255, 255, 0), (bar_x, bar_y, bar_width * health_ratio, bar_height))

    # Text
    font = pygame.font.SysFont(None, 24)
    text = font.render(f"Marcus: {marcus.lives}", True, (255, 255, 255))
    render_surface.blit(text, (bar_x + 32 + 4 , bar_y - 32))
    # Sprite
    if marcus.Health > 80:
        marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI.png").convert_alpha()
    elif marcus.Health < 80 and marcus.Health >= 60: 
        marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI2.png").convert_alpha()
    elif marcus.Health < 60 and marcus.Health >= 40: 
        marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI3.png").convert_alpha()
    elif marcus.Health < 40 and marcus.Health >= 1: 
        marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI4.png").convert_alpha()
    elif marcus.Health < 1:
        marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI5.png").convert_alpha()
    else: 
        marcus_ui = pygame.image.load("assets/images/hud/Marcus_UI.png").convert_alpha()
    render_surface.blit(marcus_ui, (bar_x, bar_y - 32 - 8 ))
    if isOnBoss == True and bossSpawned == True:
        boss_bar_width = 200
        boss_bar_height = 8
        boss_bar_x = 32
        boss_bar_y = DESIGN_HEIGHT - 16
        boss_health_ratio = metallix.health / metallix.getMaxHealth()
        mtname = font.render(f"Metallix", True, (255, 255, 255))
        render_surface.blit(mtname, (boss_bar_x , boss_bar_y - 16))
        pygame.draw.rect(render_surface, (255, 255, 255), (boss_bar_x-1, boss_bar_y-1, boss_bar_width+1, boss_bar_height+1))
        pygame.draw.rect(render_surface, (255, 0, 0), (boss_bar_x, boss_bar_y, boss_bar_width, boss_bar_height))
        pygame.draw.rect(render_surface, (255, 255, 0), (boss_bar_x, boss_bar_y, boss_bar_width * boss_health_ratio, boss_bar_height))
            
        if winScreen == True:
            render_surface.blit(winScreenSprite, (0,0))
            if winScreenMusPlayed == False:
                pygame.mixer.music.stop()
                pygame.mixer.music.load("assets/music/bgm/ENDING.mid")
                pygame.mixer.music.play(pow(2,16))
                winScreenMusPlayed = True
    marcus.frame = marcus.anim.current_frame()
    marcus.anim.update(dt * marcus.animSpeed * 10)
    for enemy in Enemy.Enemies:
        enemy.frame = enemy.anim.current_frame()
        enemy.anim.update(dt * enemy.animSpeed * 10)
    if gameoverTimer > 0:
        gameoverTimer -= dt
        gameOverText = font.render(f"Game Over", True, (255, 255, 255))
        
        render_surface.blit(gameOverText, ((DESIGN_WIDTH / 2 )-(gameOverText.width/ 2),(DESIGN_HEIGHT / 2 )-(gameOverText.height/ 2)))
        render_surface.blit(gameoverSprite,(0,0))
    scaled_surface = pygame.transform.scale(render_surface, (WINDOW_WIDTH, WINDOW_HEIGHT))
    
    if marcus.PosX > 4096 - 640:
        isOnBoss = True


    if marcus.lives == 0 and marcus.deadAnimTimer <= 0:
        pygame.mixer.music.stop()
        gameover = True
    if gameover == True and gmvrmusp == False:
        gameoverTimer = 19

        snd = pygame.mixer.Sound("assets/music/jingle/GAMEOVER.ogg")
        snd.play()
        gmvrmusp = True
    
        
    if gameoverTimer <= 0 and marcus.isDead == True and marcus.lives == 0 and gameover == True:
        pygame.quit()
        sys.exit()
    if debug == True:
        debugFont = pygame.font.SysFont("Consolas", 12)
        debugtext = debugFont.render(f" ENTTIES: {entities} ", True, (255, 255, 255))
        debugtext2 = debugFont.render(f" PosX: {marcus.PosX:.2f} | PosY {marcus.PosY:.2f} | Height: {marcus.height:.2f}", True, (255, 255, 255))
        debugtext3 = debugFont.render(f"Camera X: {camera_x:.2f} | Scrollamount: {Scrollamount:.2f}", True, (255, 255, 255))
        debugtext4 = debugFont.render(f"Jumping: {marcus.is_jumping} | Height: {marcus.height:.1f} | VSpeed: {marcus.vspeed:.1f} | Is Attacking: {marcus.is_Attacking} | AttackEnded:{marcus.attackended}", True, (255, 255, 255))
        debugtext5 = debugFont.render(f"Attack Animation Timer {marcus.attack_finish_timer} | IsDead: {marcus.isDead} | DeadAnimTimer: {marcus.deadAnimTimer}", True, (255, 255, 255))
        scaled_surface.blit(debugtext, (0, scaled_surface.height -12))
        scaled_surface.blit(debugtext2, (0, scaled_surface.height -24))
        scaled_surface.blit(debugtext3, (0, scaled_surface.height -24-12))
        scaled_surface.blit(debugtext4, (0, scaled_surface.height -24-24))
        scaled_surface.blit(debugtext5, (0, scaled_surface.height -24-24-12))
        if keysp[pygame.K_r]:
            marcus.Health = 0
        if keysp[pygame.K_b]:
            isOnBoss = True
    screen.blit(scaled_surface, (0, 0))
    pygame.display.flip()

pygame.quit()