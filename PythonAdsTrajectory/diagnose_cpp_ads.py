import pyads


AMS_NET_ID = "192.168.0.122.1.1"

PORTS = [
    10000,
    851,
    801,
    300,
    301,
    302,
    350,
    501,
    511,
    14000,
]

SYMBOLS = [
    "Untitled1_Obj1.Outputs.Axis1TargetPosition",
    "Untitled1_Obj1 (Module1).Outputs.Axis1TargetPosition",
    "TIXC^Untitled1^Untitled1_Obj1 (Module1)^Outputs^Axis1TargetPosition",
    "Outputs.Axis1TargetPosition",
]


def main():
    print(f"Local route AMS Net ID target: {AMS_NET_ID}")
    print("Testing direct C++ TcCOM symbol access...\n")

    for port in PORTS:
        print(f"ADS port {port}")
        try:
            connection = pyads.Connection(AMS_NET_ID, port)
            connection.open()
        except Exception as exc:
            print(f"  open failed: {exc}")
            continue

        try:
            for symbol in SYMBOLS:
                try:
                    value = connection.read_by_name(symbol, pyads.PLCTYPE_DINT)
                    print(f"  OK: {symbol} = {value}")
                    return
                except Exception as exc:
                    print(f"  fail: {symbol}: {exc}")
        finally:
            connection.close()

    print("\nNo tested ADS port exposed the C++ module symbol by name.")
    print("Next step: confirm the TcCOM object's ADS port/symbol access in TwinCAT.")


if __name__ == "__main__":
    main()
