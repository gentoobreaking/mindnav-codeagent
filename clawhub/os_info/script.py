import platform
import sys

def main():
    print(f"系統資訊: {platform.system()} {platform.release()}")
    print(f"Python 版本: {sys.version.split()[0]}")

if __name__ == "__main__":
    main()
