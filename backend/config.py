"""What visitors are allowed to touch. Edit this when the lab tells you which loco/switches to expose.
Empty sets mean NOTHING is allowed (fail closed)."""

ROCRAIL_IMAGES_PATH = r""

ALLOWED_LOCOS = {"BR103", "NS2418", "60337", "60470", "60508"}
ALLOWED_SWITCHES = {"sw1", "sw2", "sw3", "sw4", "sw5", "sw6", "sw7", "sw8", "sw9", "sw10"}
MAX_SPEED = 60