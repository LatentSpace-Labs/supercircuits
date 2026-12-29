# Behaviour: what to walk through

## Events
Take each group, and ask of every state: what now?
- **People**: start, stop, a long press, a button held through power-up or stuck, two at once, the wrong order.
- **Host**: each command, a value out of range, a command in the wrong state, the same command again, silence, coming back,
  two hosts, a reset of the host while this board runs on.
- **Process**: target reached, limit passed, material gone, material back, something that never arrives (timeout).
- **Sensors**: open, shorted, stuck, noisy, disagreeing with each other. Which way does each one fail, and does that look
  like a reason to switch something **on**? An open temperature sensor that reads "cold" does.
- **Actuators**: switched on and nothing happens; switched off and it goes on.
- **Hardware protection**: trips, is still tripped, is cleared by a power cut that nobody noticed.
- **Power**: applied, cut at any moment, a dip, a watchdog or brown-out reset in the middle of an action.

Several events at once: say which wins. Usually hardware protection, then faults, stop, start, normal control.

## Start, stop and restart
- One button for both: two events, `start` (pressed while stopped) and `stop` (pressed while running), each ignored where it
  cannot happen. A stop acts on the press. Its release, or a long hold, must not count as the next start.
- A fault the board has to remember through a power cut is an event at power-up ("stored trip found"), not a second initial state.
- One fault state with several codes: say which code shows when a second fault comes, so that the more dangerous one is not hidden.
- After power-up and every reset the board is in one named state with every output safe. If it should go on where it was, a person
  decided that, and the text says why it is safe.
- Clearing a fault and starting are two actions. A fault that clears itself is a warning; decide which it is.
- What the hardware forgets at power-off (a cutout latch, for example), firmware has to remember, or it is a finding.
- A protection's reset line is pulsed once per human action. Never held, never automatic: that would disable the protection.

## Settings
- The range stops at the hardware's limit **at the tolerance that hurts**: a cutout at 95 +/-4 allows less than 91, minus the
  overshoot of the control.
- Two settings can each be right and be wrong together (start level above stop level). State the rule for the pair.
- Stored settings carry a version and a check code. Say what an unknown version does.
- Who can change what: operator, service, host. A calibration value is not an operator's setting.

## Memory wear
Writes = life x worst-case rate. Rated writes = pages x records per page x erase cycles, at the highest temperature. To write
less: store only what differs from the stored value; store at most every n minutes; keep it in RAM and let the host send it again.
An erase can stop the processor for milliseconds: check it against the watchdog feed and the reaction times.

## Protocol
- For each value: address, type, step, unit, range, what an invalid reading looks like, who may write it, and the answer to a wrong value.
  One counting convention for addresses: say whether the first one is 0, and what the host's tool shows for it.
- State numbers never change their meaning. Add new ones at the end. A version register comes first.
- Actions as commands with one effect each. The answer to a repeated command is defined, because hosts repeat.
- Values that belong together are read in one request.
- Address and other bus settings: how does the installer set them, when every new board is alike?
- **Modbus RTU** (Modbus over Serial Line specification, modbus.org): 11 bits per character, so 8 data bits with parity or two
  stop bits; 3.5 characters of silence between frames, a fixed 1.75 ms above 19200 baud; addresses 1 to 247, 0 is broadcast.
  8N1 is common but is not the specification's format: agree it with the host's owner.
- Time on the bus includes both silences, the answer delay and the host's own pause. Leave room for repeats.

## What a developer needs beside the behaviour
Processor and its datasheet revision; pins with their level at reset; sensor curves and divider values; the debug connector;
whether the low-voltage side is isolated, and so whether a debugger may be connected with mains on; what the bootloader and
update path are; what evidence the compliance owner wants from the software; a set of tests that says when it is done. What is
missing goes on the list of open points with a name.
