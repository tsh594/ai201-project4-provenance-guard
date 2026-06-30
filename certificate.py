# Simple in-memory certificate store for demo purposes.
# In production, you'd persist this.

certified_creators = set()

def verify_creator(creator_id, extra_sample):
    """
    Verification step: we check if the extra sample passes a simple stylometric test
    (e.g., high variance) to prove human writing.
    """
    from signals import signal_stylometric
    score = signal_stylometric(extra_sample)
    # If stylometric score < 0.4 (i.e., human-like), we certify.
    if score < 0.4:
        certified_creators.add(creator_id)
        return True
    return False

def is_certified(creator_id):
    return creator_id in certified_creators