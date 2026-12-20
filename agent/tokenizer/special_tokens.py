"""Fixed token id layout of the Git Code byte-level BPE tokenizer.

    0..3      special tokens: PAD, BOS, EOS, UNK
    4..259    the 256 byte values (byte value + BYTE_OFFSET)
    260..     learned merges, in the order they were learned

Special tokens come first so that PAD is id 0, which keeps zero-filled
padded batches valid. This layout is part of serialization format
version 1 and must not change without bumping that version.
"""

PAD_TOKEN = "<|pad|>"
BOS_TOKEN = "<|bos|>"
EOS_TOKEN = "<|eos|>"
UNK_TOKEN = "<|unk|>"

SPECIAL_TOKENS = (PAD_TOKEN, BOS_TOKEN, EOS_TOKEN, UNK_TOKEN)

PAD_ID = 0
BOS_ID = 1
EOS_ID = 2
UNK_ID = 3

NUM_SPECIAL_TOKENS = len(SPECIAL_TOKENS)
NUM_BYTE_TOKENS = 256
BYTE_OFFSET = NUM_SPECIAL_TOKENS
BASE_VOCAB_SIZE = NUM_SPECIAL_TOKENS + NUM_BYTE_TOKENS
