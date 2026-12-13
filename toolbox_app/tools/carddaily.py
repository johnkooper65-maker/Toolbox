"""Daily challenge mode for the card games: the game is dealt from the day's seed, nothing is saved, there are no cheats, and winning it keeps the streak
going (and may unlock a reward). A mixin for CardGameApp and Klondike (SolitaireApp)."""
from toolbox_app import daily_engine, daily_store


class DailyMode:
    daily = None                       # the challenge being played (daily_engine.challenge), or None in a normal game
    daily_result = None

    def setup_daily(self, game_key):
        ctx = getattr(self.tool, "daily_ctx", None)
        self.daily = ctx if isinstance(ctx, dict) and ctx.get("game") == game_key else None
        self.daily_result = None
        return self.daily

    # ---- hints: a daily challenge allows only a few (daily_store.HINT_LIMIT) so it cannot just be solved with the button
    def hint_label(self):
        """The text of the Hint button."""
        if self.daily:
            return "Hint (%d)" % daily_store.hints_left(self.daily["day"])
        return "Hint"

    def hint_refused(self):
        """True (after saying so) when this is a daily challenge and no hints are left."""
        if not self.daily or daily_store.hints_left(self.daily["day"]) > 0:
            return False
        try:
            self.sfx("error")
            self.hint.config(text="No hints left: a daily challenge allows %d." % daily_store.HINT_LIMIT)
        except Exception:                                    # noqa: BLE001
            pass
        return True

    def hint_spent(self):
        """A hint was shown: count it in a daily challenge and update the button."""
        if not self.daily:
            return
        left = daily_store.use_hint(self.daily["day"])
        btn = getattr(self, "hint_btn", None)
        if btn is not None:
            try:
                btn.config(text="Hint (%d)" % left)
            except Exception:                                # noqa: BLE001
                pass

    def daily_has_progress(self):
        """True while a daily board has been played a bit and is not won: leaving (or restarting) throws it away."""
        if not self.daily or self.daily_result:
            return False
        g = getattr(self, "game", None)
        if g is None:
            return False
        try:
            if g.won():
                return False
        except Exception:                                    # noqa: BLE001
            return False
        return bool(len(getattr(self, "log", None) or ()) or getattr(g, "moves", 0))

    def daily_ok_to_drop(self, what="leave"):
        """Ask before throwing the board away. True = go ahead (nothing to lose, or the person said yes)."""
        if not self.daily_has_progress():
            return True
        return bool(self.tool.ask_unsaved(what))

    def daily_complete(self):
        """The challenge was won: keep the streak, work out what was unlocked, tell the arcade (the Daily screen shows it)."""
        if not self.daily:
            return None
        st, new, already = daily_store.complete(self.daily["day"])
        self.daily_result = {"streak": daily_engine.streak(st, self.daily["day"]), "new": [r[2] for r in new], "already": already,
                             "total": st["total"]}
        self.tool.daily_flash = dict(self.daily_result, day=self.daily["day"])
        try:
            from toolbox_app import rewards_apply
            rewards_apply.apply_all(self.tool.launcher())
        except Exception:                                    # noqa: BLE001
            pass
        return self.daily_result

    def daily_lines(self):
        """The lines under 'YOU WON' in a daily challenge."""
        r = self.daily_result
        if not r:
            return []
        if r["already"]:
            return ["Daily challenge: already done today"]
        lines = ["DAILY CHALLENGE COMPLETE   -   %d day%s in a row" % (r["streak"], "" if r["streak"] == 1 else "s")]
        if r["new"]:
            lines.append("NEW REWARD: " + ", ".join(r["new"]))
        return lines

    def daily_leave(self):
        """The winning show is over: back to the Daily challenge screen."""
        try:
            self.tool.after(150, lambda: self.tool.open_game("daily"))
        except Exception:                                    # noqa: BLE001
            pass
