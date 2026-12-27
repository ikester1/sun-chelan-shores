"""Stateful Sand Filter control analysis bound to the native controller drawing."""

from dataclasses import dataclass

from tools.electrical.lakeside import Contact, Inputs, LakePanel, Mode


@dataclass(frozen=True)
class SandFault:
    component: str
    mode: str


class SandPanel:
    """Evaluate ideal switching and independently observed control pickoffs."""

    def __init__(self, drawing, on, period, lag_delay, lag_run, selected=0):
        if not (0 < on < period and lag_delay > 0 and lag_run > 0 and selected in (0, 1)):
            raise ValueError("Invalid Sand Filter timing or initial selection")
        self.on, self.period, self.delay, self.shot = on, period, lag_delay, lag_run
        self.selected = selected
        self.lead_origin = self.lag_origin = self.shot_origin = self.last = None
        self.latched = False
        self.prior_s1 = False
        self.nets = {
            name: drawing.by_label(name)
            for name in ("IN.COM1", "L1M", "L2M", *(f"IN{i}" for i in range(11)))
        }
        self.line = self.nets["IN2"]

        def pin(ref, number):
            terminal = drawing.terminal(ref, number=number)
            return drawing.terminal_nets[terminal]

        def contact(ref, first, second):
            return Contact(f"{ref}:{first}-{second}", (pin(ref, first), pin(ref, second)))

        self.floats = tuple(contact(f"F{i}", "1", "2") for i in range(1, 6))
        self.low_control = contact("R2", "1", "4")
        self.low_permit = contact("R1", "6", "8")
        self.high_permit = contact("R2", "6", "8")
        self.lead_hold = contact("R3", "6", "8")
        self.lead_supply = contact("R3", "1", "3")
        self.s1_contact = contact("Time_Delay_Relay", "1", "3")
        self.lag_interlock = contact("Time_Delay_Relay", "8", "5")
        self.lag_delay = contact("TR1", "15", "18")
        self.lag_shot = contact("TR2", "15", "18")
        self.lag_delay_supply = pin("TR1", "A1")
        self.lag_shot_supply = pin("TR2", "A1")
        self.ro_supply = pin("R1", "2")
        self.outputs = tuple(pin("Alternating_Relay1", n) for n in ("8", "7"))
        self.motors = tuple(pin(f"M{i}", "2") for i in (1, 2))
        self.selectors = {
            mode: tuple(contact(f"SW{i}", pole, "3") for i in (1, 2))
            for mode, pole in ((Mode.AUTO, "1"), (Mode.MAN, "4"))
        }
        self.aux = tuple(
            Contact(
                f"Contactor{i}:13NO-14NO",
                (
                    drawing.terminal_nets[drawing.terminal(f"Contactor{i}", name="13NO")],
                    pin(f"Contactor{i}", "14NO"),
                ),
            )
            for i in (1, 2)
        )
        self.current_switches = tuple(contact(f"CS{i}", "A", "B") for i in (1, 2))
        expected = {
            "IN0": [("F1", "1"), ("R2", "2")],
            "IN1": [("F5", "2"), ("R2", "1")],
            "IN2": [
                ("CS1", "A"),
                ("CS2", "A"),
                ("U1", "2"),
                ("F1", "2"),
                ("F5", "1"),
                ("Alternating_Relay1", "3"),
            ],
            "IN3": [("F4", "1"), ("F2", "1"), ("F3", "1"), ("R3", "6")],
            "IN4": [("F3", "2"), ("R3", "7"), ("R3", "8"), ("Time_Delay_Relay", "2")],
            "IN5": [("F2", "2"), ("Time_Delay_Relay", "8")],
            "IN6": [("CS1", "B")],
            "IN7": [("CS2", "B")],
            "IN8": [("F4", "2"), ("R1", "8"), ("R2", "8")],
            "IN9": [("Time_Delay_Relay", "3"), ("Alternating_Relay1", "1")],
            "IN10": [("TR2", "18"), ("Alternating_Relay1", "2")],
            "IN.COM1": [
                ("R1", "7"),
                ("R2", "7"),
                ("R3", "2"),
                ("Time_Delay_Relay", "7"),
                ("TR1", "A2"),
                ("TR2", "A2"),
                ("M1", "1"),
                ("M2", "1"),
            ],
            "L1M": [("U2", "2"), ("Contactor1", "3L2"), ("Contactor2", "3L2")],
            "L2M": [("U3", "2"), ("Contactor1", "1L1"), ("Contactor2", "1L1")],
        }
        if len(set(self.nets.values())) != len(self.nets):
            raise ValueError("Sand Filter pickoff or supply nets are joined")
        for name, endpoints in expected.items():
            LakePanel.require_net(self.nets[name], *(pin(*endpoint) for endpoint in endpoints))
        for i in range(2):
            LakePanel.require_net(self.aux[i].terminals[1], pin(f"MS{i + 1}", "13"))
            if self.aux[i].terminals[1] in self.nets.values():
                raise ValueError("An auxiliary contact is joined to a monitored net")
            LakePanel.require_net(self.outputs[i], self.selectors[Mode.AUTO][i].terminals[0])
            LakePanel.require_net(self.motors[i], self.selectors[Mode.AUTO][i].terminals[1])
            LakePanel.require_net(
                self.line, self.selectors[Mode.MAN][i].terminals[0], self.aux[i].terminals[0]
            )
        if len(set(self.motors)) != 2:
            raise ValueError("Sand Filter selector outputs must be separate")
        LakePanel.require_net(
            self.lag_delay_supply, self.lag_interlock.terminals[1], self.lag_delay.terminals[0]
        )
        LakePanel.require_net(
            self.lag_shot_supply, self.lag_delay.terminals[1], self.lag_shot.terminals[0]
        )

    def step(self, event: Inputs, fault: SandFault | None = None, starters=(True, True)):
        if self.last is not None and event.second < self.last:
            raise ValueError("Input events must be chronological")
        self.last = event.second
        coils, contacts = [], []
        seeds = {self.line} if event.control_power else set()

        def failed(component, mode):
            return fault == SandFault(component, mode)

        def node_live(net):
            return net in LakePanel.walk(seeds, contacts)

        def switch(contact, closed):
            if not failed(contact.label, "open") and (closed or failed(contact.label, "closed")):
                contacts.append(contact)

        states = (
            event.high_wet,
            event.lag_wet,
            event.lead_wet,
            event.stop_wet,
            event.redundant_off_wet,
        )
        for contact, wet in zip(self.floats, states, strict=True):
            switch(contact, wet)
        high = node_live(self.nets["IN0"]) and not failed("R2", "no-actuation")
        switch(self.low_control, not high)
        low = node_live(self.ro_supply) and not failed("R1", "no-actuation")
        switch(self.low_permit, low)
        switch(self.high_permit, high)
        switch(self.lead_hold, self.latched and node_live(self.nets["IN3"]))
        lead_request = node_live(self.nets["IN4"])
        lead = lead_request and not failed("R3", "no-actuation")
        self.latched = lead
        if lead and self.lead_hold not in contacts:
            switch(self.lead_hold, True)
        switch(self.lead_supply, lead)
        if not lead_request or failed("Time_Delay_Relay", "no-actuation"):
            self.lead_origin = None
        elif self.lead_origin is None:
            self.lead_origin = event.second
        dose = (
            self.lead_origin is not None
            and (event.second - self.lead_origin) % self.period < self.on
        )
        switch(self.s1_contact, dose)
        switch(self.lag_interlock, not dose)
        delay_power = node_live(self.lag_delay_supply) and not failed("TR1", "no-actuation")
        if not delay_power:
            self.lag_origin = None
        elif self.lag_origin is None:
            self.lag_origin = event.second
        delayed = self.lag_origin is not None and event.second - self.lag_origin >= self.delay
        switch(self.lag_delay, delayed)
        shot_power = node_live(self.lag_shot_supply) and not failed("TR2", "no-actuation")
        if not shot_power:
            self.shot_origin = None
        elif self.shot_origin is None:
            self.shot_origin = event.second
        shot = shot_power and event.second - self.shot_origin < self.shot
        switch(self.lag_shot, shot)
        s1, s2 = (node_live(self.nets[key]) for key in ("IN9", "IN10"))
        uncertainties = []
        if event.lock is not None:
            self.selected = event.lock
            if s2:
                uncertainties.append("Locked-selector Lag routing requires field verification")
        elif (
            self.prior_s1
            and not s1
            and event.control_power
            and not failed("Alternating_Relay1", "stuck-selection")
        ):
            self.selected = 1 - self.selected
        if not event.control_power:
            uncertainties.append(
                "Alternator selection after supply loss requires field verification"
            )
        self.prior_s1 = s1
        for pin, request in ((self.selected, s1), (1 - self.selected, s2 and event.lock is None)):
            if request and event.control_power and not failed("Alternating_Relay1", "no-actuation"):
                contacts.append(
                    Contact(f"Alternating_Relay1:output-{pin + 1}", (self.line, self.outputs[pin]))
                )
        for index, mode in enumerate(event.modes):
            if mode != Mode.OFF:
                switch(self.selectors[mode][index], True)
        for index, net in enumerate(self.motors):
            ref = f"M{index + 1}"
            coil_on = node_live(net) and not failed(ref, "no-actuation")
            if coil_on:
                coils.append(ref)
                switch(self.aux[index], True)
            # A healthy switch senses the motor path. A stuck contact still has its own L1 feed.
            switch(
                self.current_switches[index],
                coil_on and starters[index] and not failed(f"MS{index + 1}", "open"),
            )
        for ref, energized in (
            ("R1", low),
            ("R2", high),
            ("R3", lead),
            ("Time_Delay_Relay", self.lead_origin is not None),
            ("TR1", delay_power),
            ("TR2", shot_power),
        ):
            if energized:
                coils.append(ref)
        energized = LakePanel.walk(seeds, contacts)
        return {
            "second": event.second,
            "selected": self.selected + 1,
            "timed_lead": "dose"
            if dose
            else "rest"
            if self.lead_origin is not None
            else "unpowered",
            "lag_timer": "shot"
            if shot
            else "expired"
            if shot_power
            else "delay"
            if delay_power
            else "unpowered",
            "coils": sorted(coils),
            "closed_contacts": sorted(contact.label for contact in contacts),
            "energized_nets": energized,
            "pickoffs": {
                key: net in energized
                for key, net in self.nets.items()
                if key.startswith("IN") and key[2:].isdigit()
            },
            "starter_path_permissive": [
                bool(ready and not failed(f"MS{i}", "open")) for i, ready in enumerate(starters, 1)
            ],
            "uncertainties": uncertainties,
        }
