import argparse
import uvicorn


def main():
    cli = argparse.ArgumentParser(description="Open the local AbcdE research workbench")
    cli.add_argument("--port", type=int, default=8788)
    args = cli.parse_args()
    uvicorn.run("abcde.server:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
