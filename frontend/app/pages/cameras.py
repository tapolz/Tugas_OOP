from __future__ import annotations

import re
from tkinter import messagebox

import customtkinter as ctk

import api
import config as C
from widgets import Page, PageHeader, StateMessage, banner

MODE_LABEL = {"while_watched": "While watched", "always": "Always"}
MODE_HINT = {
	"while_watched": "Pulls the stream only while someone is watching.",
	"always": "Pulls the stream continuously in the background.",
}


def validate(values: dict[str, str]) -> dict[str, str]:
	e: dict[str, str] = {}
	if not values["name"]:
		e["name"] = "Name is required."
	p = values["pathName"]
	if not p:
		e["pathName"] = "Path name is required."
	elif not re.fullmatch(r"[A-Za-z0-9_-]+", p):
		e["pathName"] = "Only letters, digits, '-', and '_' are allowed."
	h = values["host"]
	if not h:
		e["host"] = "Host is required."
	elif not re.fullmatch(r"[A-Za-z0-9.-]+", h):
		e["host"] = "Invalid IP address or domain name."
	port = values["port"]
	if not port:
		e["port"] = "Port is required."
	elif not (port.isdigit() and 1 <= int(port) <= 65535):
		e["port"] = "Port must be a number between 1 and 65535."
	if not values["stream"]:
		e["stream"] = "Stream is required."
	return e


class Field(ctk.CTkFrame):
	def __init__(self, master, label: str, placeholder: str = "", required=False, show=None,
							hint: str = ""):
		super().__init__(master, fg_color="transparent")
		ctk.CTkLabel(self, text=label + (" *" if required else ""), anchor="w",
									text_color=C.TEXT, font=ctk.CTkFont(size=12, weight="bold")).pack(fill="x")
		self.entry = ctk.CTkEntry(self, placeholder_text=placeholder, show=show,
															border_color=C.BORDER, fg_color="white", text_color=C.TEXT)
		self.entry.pack(fill="x", pady=(4, 0))
		self.note = ctk.CTkLabel(self, text=hint, anchor="w", text_color=C.FAINT,
															font=ctk.CTkFont(size=11))
		if hint:
			self.note.pack(fill="x")
		self._hint = hint

	def get(self) -> str:
		return self.entry.get().strip()

	def clear(self) -> None:
		self.entry.delete(0, "end")

	def set_error(self, msg: str | None) -> None:
		self.entry.configure(border_color=C.DANGER if msg else C.BORDER)
		text = msg or self._hint
		if text:
			self.note.configure(text=text, text_color=C.DANGER if msg else C.FAINT)
			self.note.pack(fill="x")
		else:
			self.note.pack_forget()

	def set_enabled(self, on: bool) -> None:
		self.entry.configure(state="normal" if on else "disabled")


class CameraForm(ctk.CTkFrame):
	def __init__(self, master, on_success):
		super().__init__(master, fg_color=C.CARD, border_width=1, border_color=C.BORDER,
											corner_radius=12, width=360)
		self.on_success = on_success
		ctk.CTkLabel(self, text="Add a camera", anchor="w", text_color=C.TEXT,
									font=ctk.CTkFont(size=16, weight="bold")).pack(fill="x", padx=20, pady=(20, 8))
		self.msg_box = ctk.CTkFrame(self, fg_color="transparent")
		self.msg_box.pack(fill="x", padx=20)
		self.msg: ctk.CTkLabel | None = None

		self.f_name = Field(self, "Name", "area", required=True)
		self.f_path = Field(self, "Path name", "area", required=True,
												hint="Letters, digits, - and _. Can't be changed later.")
		self.f_host = Field(self, "Host", "192.168.1.80", required=True)
		for f in (self.f_name, self.f_path, self.f_host):
				f.pack(fill="x", padx=20, pady=4)

		row = ctk.CTkFrame(self, fg_color="transparent")
		row.pack(fill="x", padx=20)
		row.grid_columnconfigure((0, 1), weight=1, uniform="a")
		self.f_port = Field(row, "Port", "8080", required=True)
		self.f_stream = Field(row, "Stream", "stream1", required=True)
		self.f_port.grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=4)
		self.f_stream.grid(row=0, column=1, sticky="ew", padx=(6, 0), pady=4)
		self.f_user = Field(row, "Username")
		self.f_pass = Field(row, "Password", show="•")
		self.f_user.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=4)
		self.f_pass.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=4)

		ctk.CTkLabel(self, text="Connect", anchor="w", text_color=C.TEXT,
									font=ctk.CTkFont(size=12, weight="bold")).pack(fill="x", padx=20, pady=(8, 4))
		self.mode = ctk.CTkSegmentedButton(self, values=list(MODE_LABEL.values()),
																				command=lambda _v: self._update_hint())
		self.mode.set(MODE_LABEL["while_watched"])
		self.mode.pack(anchor="w", padx=20)
		self.hint = ctk.CTkLabel(self, text=MODE_HINT["while_watched"], anchor="w",
															text_color=C.MUTED, font=ctk.CTkFont(size=11))
		self.hint.pack(fill="x", padx=20, pady=(4, 0))

		self.btn = ctk.CTkButton(self, text="Add camera", width=130, corner_radius=20,
															fg_color=C.ACCENT, hover_color=C.ACCENT_HOVER, command=self.submit)
		self.btn.pack(anchor="e", padx=20, pady=20)
		self._fields = [self.f_name, self.f_path, self.f_host, self.f_port, self.f_stream,
										self.f_user, self.f_pass]

	def _mode_key(self) -> str:
		label = self.mode.get()
		return next(k for k, v in MODE_LABEL.items() if v == label)

	def _update_hint(self) -> None:
		self.hint.configure(text=MODE_HINT[self._mode_key()])

	def _show(self, text: str | None, ok: bool = False) -> None:
		if self.msg:
			self.msg.destroy()
			self.msg = None
		if text:
			self.msg = banner(self.msg_box, text, ok=ok)
			self.msg.pack(fill="x", pady=(0, 8))

	def _busy(self, on: bool) -> None:
		self.btn.configure(state="disabled" if on else "normal",
												text="Menambah..." if on else "Add camera")
		for f in self._fields:
			f.set_enabled(not on)

	def submit(self) -> None:
		self._show(None)
		v = {k: f.get() for k, f in (("name", self.f_name), ("pathName", self.f_path),
																	("host", self.f_host), ("port", self.f_port),
																	("stream", self.f_stream))}
		errors = validate(v)
		for key, f in (("name", self.f_name), ("pathName", self.f_path), ("host", self.f_host),
										("port", self.f_port), ("stream", self.f_stream)):
			f.set_error(errors.get(key))
		if errors:
			return
		payload = {**v, "port": int(v["port"]), "connectMode": self._mode_key()}
		if self.f_user.get():
			payload["username"] = self.f_user.get()
		if self.f_pass.entry.get():
			payload["password"] = self.f_pass.entry.get()
		self._busy(True)
		api.run_bg(lambda: api.create_camera(payload), self._ok, self._fail)

	def _ok(self, cam: dict) -> None:
		self._busy(False)
		for f in self._fields:
			f.clear()
		self._show("Camera added successfully!", ok=True)
		self.after(3000, lambda: self._show(None))
		self.on_success(cam)

	def _fail(self, e: Exception) -> None:
		self._busy(False)
		self._show(str(e))


class CamerasPage(Page):
	def __init__(self, master):
		super().__init__(master, fg_color="transparent")
		self.grid_rowconfigure(1, weight=1)
		self.grid_columnconfigure(0, weight=1)
		self.header = PageHeader(self, "Cameras")
		self.header.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 16))
		self.cameras: list[dict] = []
		self.body: ctk.CTkBaseClass | None = None
		self.form: CameraForm | None = None
		self.form_wrap: ctk.CTkScrollableFrame | None = None
		self.list_frame: ctk.CTkScrollableFrame | None = None

	def on_show(self) -> None:
		self._clear()
		self.body = StateMessage(self, "Memuat kamera...")
		self.body.grid(row=1, column=0, columnspan=2, sticky="nsew")
		api.run_bg(api.list_cameras, self._loaded, self._error)

	def on_hide(self) -> None:
		pass

	def _clear(self) -> None:
		for w in (self.body, self.form_wrap, self.list_frame):
			if w is not None:
				w.destroy()
		self.body = self.form = self.form_wrap = self.list_frame = None

	def _error(self, e: Exception) -> None:
		self._clear()
		self.header.set_sub("")
		self.body = StateMessage(self, str(e), title="Camera list didn't load", error=True,
															on_retry=self.on_show)
		self.body.grid(row=1, column=0, columnspan=2, sticky="nsew")

	def _loaded(self, cams: list[dict]) -> None:
		self._clear()
		self.cameras = cams
		self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
		self.list_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 16))
		self.form_wrap = ctk.CTkScrollableFrame(self, width=380, fg_color="transparent")
		self.form_wrap.grid(row=1, column=1, sticky="ns")
		self.form = CameraForm(self.form_wrap, on_success=self._added)
		self.form.pack(fill="x")
		self._render_list()

	def _render_list(self) -> None:
		self.header.set_sub(f"{len(self.cameras)} cameras")
		lf = self.list_frame
		if lf is None:
			return
		for w in lf.winfo_children():
			w.destroy()
		if not self.cameras:
			StateMessage(lf, "Belum ada kamera. Tambahkan lewat form di kanan.",
										title="Daftar kosong").pack(fill="x")
			return
		for cam in self.cameras:
			row = ctk.CTkFrame(lf, fg_color="transparent")
			row.pack(fill="x")
			inner = ctk.CTkFrame(row, fg_color="transparent")
			inner.pack(fill="x", pady=12)
			left = ctk.CTkFrame(inner, fg_color="transparent")
			left.pack(side="left", fill="x", expand=True)
			ctk.CTkLabel(left, text=cam["name"], anchor="w", text_color=C.TEXT,
										font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x")
			ctk.CTkLabel(left, text=cam["url"], anchor="w", text_color=C.MUTED,
										font=ctk.CTkFont(family="Courier", size=11)).pack(fill="x")
			ctk.CTkLabel(inner, text=MODE_LABEL.get(cam.get("connectMode", ""), "While watched"),
										text_color=C.MUTED).pack(side="left", padx=16)
			ctk.CTkButton(inner, text="Delete", width=70, fg_color="transparent",
										text_color=C.MUTED, hover_color=C.DANGER_BG,
										command=lambda c=cam: self._delete(c)).pack(side="left")
			ctk.CTkFrame(row, height=1, fg_color=C.BORDER).pack(fill="x")

	def _added(self, cam: dict) -> None:
		self.cameras.insert(0, cam)
		self._render_list()

	def _delete(self, cam: dict) -> None:
		if not messagebox.askyesno("Hapus kamera", f'Yakin ingin menghapus kamera "{cam["name"]}"?'):
			return

		def ok(_) -> None:
			self.cameras = [c for c in self.cameras if c["id"] != cam["id"]]
			self._render_list()

		def fail(e: Exception) -> None:
			messagebox.showerror("Gagal menghapus", str(e))

		api.run_bg(lambda: api.delete_camera(cam["id"]), ok, fail)