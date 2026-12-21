"""Run the offline processing pipeline over a JSONL of already acquired records."""
from __future__ import annotations
import argparse,sys
from pathlib import Path
from agent.tokenizer.byte_bpe import ByteLevelBPETokenizer
from .config import PipelineConfig
from .models import PipelineRecord
from .service import DatasetPipeline

def build_parser():
    parser=argparse.ArgumentParser(description="Git Code dataset pipeline (02.04-02.13)")
    parser.add_argument("--input",required=True,help="JSONL containing permission-gated acquired PipelineRecord objects")
    parser.add_argument("--tokenizer",required=True,help="path to the existing Git Code BPE tokenizer JSON")
    parser.add_argument("--config",default="configs/dataset_pipeline_config.json")
    parser.add_argument("--raw-store",default=None)
    parser.add_argument("--processed-root",default=None)
    parser.add_argument("--manifests-root",default=None)
    return parser

def main(argv=None):
    args=build_parser().parse_args(argv)
    try:
        config=PipelineConfig.from_json(Path(args.config).read_text(encoding="utf-8"))
        tokenizer=ByteLevelBPETokenizer.load(args.tokenizer)
        records=[]
        with Path(args.input).open("r",encoding="utf-8") as handle:
            for number,line in enumerate(handle,1):
                if not line.strip(): continue
                try: records.append(PipelineRecord.from_json(line))
                except Exception as exc: raise ValueError(f"input line {number}: {exc}") from exc
        pipeline=DatasetPipeline(raw_store=args.raw_store or config.raw_store_path,tokenizer=tokenizer,config=config,processed_root=args.processed_root,manifests_root=args.manifests_root)
        result=pipeline.process(records)
        print(f"Processed records: {len(result['records'])}")
        print(f"Dataset version: {result['manifest']['dataset_version']}")
        print(f"Processed artifact: {result['processed_path']}")
        print(f"Version manifest: {result['version_path']}")
        return 0
    except (OSError,ValueError,TypeError) as exc:
        print(f"pipeline error: {exc}",file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
