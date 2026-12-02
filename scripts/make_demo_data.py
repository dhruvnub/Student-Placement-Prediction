"""Generate a synthetic dataset for trying the dashboard without Azure storage."""

import argparse
import csv
import random
from pathlib import Path

COLUMNS = (
    "CGPA", "Internships", "Projects", "AptitudeTestScore", "SoftSkillsRating",
    "SSC_Marks", "HSC_Marks", "PlacementStatus",
)


def make_demo_data(path):
    randomizer = random.Random(42)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for _ in range(320):
            cgpa = round(randomizer.uniform(6.5, 9.1), 1)
            internships = randomizer.randint(0, 2)
            projects = randomizer.randint(0, 3)
            aptitude = randomizer.randint(60, 90)
            soft_skills = round(randomizer.uniform(3.0, 4.8), 1)
            ssc_marks = randomizer.randint(55, 90)
            hsc_marks = randomizer.randint(57, 88)
            score = cgpa + 0.35 * internships + 0.03 * aptitude + randomizer.uniform(-0.8, 0.8)
            label = "Placed" if score >= 10.5 else "NotPlaced"
            writer.writerow((cgpa, internships, projects, aptitude, soft_skills, ssc_marks, hsc_marks, label))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".demo/students.csv"))
    args = parser.parse_args()
    make_demo_data(args.output)


if __name__ == "__main__":
    main()
