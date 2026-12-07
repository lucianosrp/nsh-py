"""A mock settings page, showcasing a small selection of inputs and styles."""

import nsh

FIELD = "border border-border rounded-md px-3 py-2 text-foreground"
HEADING = "text-sm font-semibold"
DANGER = "bg-destructive"
DIFFICULTIES = ["Easy", "Normal", "Hard"]

BUTTON_ENABLE = "Enable dangerous setting"
BUTTON_DISABLE = "Disable dangerous setting"


class SettingsPage(nsh.Component):
    email: str = ""
    username: str = ""
    setting_1: bool = False
    setting_2: bool = False
    setting_3: bool = False
    optional_1: bool = False
    optional_2: bool = True
    dangerous: bool = False
    dangerous_locked: bool = True
    difficulty: str = "Easy"
    status: str = "Not saved yet"

    def toggle_dangerous_lock(self):
        self.dangerous_locked = not self.dangerous_locked

    def save(self):
        toggles = sum([self.setting_1, self.setting_2, self.setting_3])
        options = sum([self.optional_1, self.optional_2, self.dangerous])
        self.status = (
            f"Saved {self.username or 'anonymous'} on {self.difficulty}: "
            f"{toggles} of 3 settings, {options} of 3 options"
        )

    def delete_account(self):
        self.email = ""
        self.username = ""
        self.status = "Account deleted"

    def view(self):
        s = self.signals
        profile_section = nsh.card(
            nsh.text("Account details: ", class_=HEADING),
            nsh.input(s.email, placeholder="Email", class_=FIELD, test_id="email"),
            nsh.input(s.username, placeholder="Username", class_=FIELD, test_id="username"),
            class_="mb-3",
        )
        toggle_section = nsh.card(
            nsh.text("Random toggles: ", class_=HEADING),
            nsh.switch("Setting 1", checked=s.setting_1, test_id="toggle1"),
            nsh.switch("Setting 2", checked=s.setting_2, test_id="toggle2"),
            nsh.switch("Setting 3", checked=s.setting_3, test_id="toggle3"),
            class_="mb-3",
        )
        checkboxes_section = nsh.card(
            nsh.text("Optional settings: ", class_=HEADING),
            nsh.checkbox(
                "Optional Setting 1 (default unchecked)",
                checked=s.optional_1,
                test_id="checkbox1",
            ),
            nsh.checkbox(
                "Optional Setting 2 (default checked)",
                checked=s.optional_2,
                test_id="checkbox2",
            ),
            nsh.checkbox(
                "Dangerous Setting (enable below)",
                checked=s.dangerous,
                disabled=s.dangerous_locked,
                test_id="checkbox3",
            ),
            class_="mb-3",
        )
        difficulty_section = nsh.card(
            nsh.text("Select a difficulty: ", class_=HEADING),
            nsh.select(
                s.difficulty,
                options=DIFFICULTIES,
                placeholder="Select a difficulty",
                accessibility_label="Difficulty",
                test_id="difficulty",
            ),
            class_="mb-3",
        )
        danger_zone = nsh.card(
            nsh.text("Don't touch unless you know what you're doing!", class_="text-sm"),
            nsh.button(
                "Delete Account (dangerous!)",
                on_press=self.delete_account,
                class_=DANGER,
                test_id="deletebutton",
            ),
            nsh.button(
                lambda: BUTTON_ENABLE if self.dangerous_locked else BUTTON_DISABLE,
                on_press=self.toggle_dangerous_lock,
                class_=DANGER,
                test_id="togglebutton",
            ),
            class_="mb-3",
        )
        save_button_cluster = nsh.card(
            # A button needs an `on_press`: without one nothing handles a
            # press, so a test's `press()` finds nothing to press.
            nsh.button("Save", on_press=self.save, test_id="savebutton"),
            nsh.button("Exit without saving", on_press=nsh.quit, test_id="quitbutton"),
            nsh.text(s.status, class_="text-sm text-muted-foreground", test_id="status"),
            class_="mb-3",
        )

        return nsh.scroll(
            profile_section,
            toggle_section,
            checkboxes_section,
            difficulty_section,
            danger_zone,
            save_button_cluster,
            class_="flex-1 p-6",
        )


if __name__ == "__main__":
    nsh.run(SettingsPage, title="Settings")
