from app.core.benchmark import run_benchmark, run_special_tests


if __name__ == "__main__":
    metrics = run_benchmark()
    print(metrics)
    special = run_special_tests()
    print(special)
