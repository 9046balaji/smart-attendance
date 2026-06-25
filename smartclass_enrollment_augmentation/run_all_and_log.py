import os
import subprocess
import sys


def run_script_and_save_log(script_name, args=None):
    if args is None:
        args = []
    log_name = script_name.replace(".py", "") + ".log"
    log_path = os.path.join("logs", log_name)
    print(f"Running: python {script_name} {' '.join(args)} -> {log_path}")

    cmd = [sys.executable, script_name, *args]

    # Run subprocess and capture both stdout and stderr
    result = subprocess.run(cmd, capture_output=True)

    # Try decoding with utf-8 first, fallback to cp1252, then ignore
    output = ""
    for enc in ["utf-8", "cp1252", "latin1"]:
        try:
            output = result.stdout.decode(enc) + "\n" + result.stderr.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not output:
        output = (
            result.stdout.decode("utf-8", errors="replace")
            + "\n"
            + result.stderr.decode("utf-8", errors="replace")
        )

    # Save the log file in UTF-8
    os.makedirs("logs", exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(output)

    print(f"  Completed with exit code: {result.returncode}")
    return result.returncode


def main():
    scripts = [
        ("verify_model_paths.py", []),
        ("smoke_test.py", []),
        ("test_agent_integration.py", []),
        ("test_edge_compiler.py", []),
        ("test_production_agents.py", []),
        ("test_real_students.py", []),
        ("test_real_students_detailed.py", []),
        ("quick_agent_test.py", []),
    ]

    results = {}
    for script, args in scripts:
        code = run_script_and_save_log(script, args)
        results[script] = code

    print("\nSummary of runs:")
    for script, code in results.items():
        print(f"  {script}: {code}")


if __name__ == "__main__":
    main()
