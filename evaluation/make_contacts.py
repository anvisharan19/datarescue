"""Makes labelled, fake Indian contact lists. Dev and sealed sets share no names, streets or areas.
Includes hard non-duplicates: relatives sharing a home (often a phone), and strangers with the same name."""

import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

POOLS = {
    "dev": dict(
        given="Rahul Priya Amit Sneha Vikram Anjali Rohan Kavya Arjun Pooja Suresh Lakshmi Karthik Divya Manoj Neha Sanjay Meena Aditya Ritu Imran Fatima Joseph Harpreet Deepak Swati Ganesh Shreya Nikhil Asha".split(),
        sur="Sharma Patel Reddy Iyer Singh Nair Gupta Khan Das Joshi Verma Pillai Mehta Rao Thomas Kaur Mishra Kulkarni Bose Yadav".split(),
        street="MG|Gandhi|Station|Temple|Lake View|Nehru|Park|College|Market|Church".split("|"),
        area="Adyar|Velachery|Andheri|Kothrud|Indiranagar|Salt Lake|Banjara Hills|Karol Bagh".split("|"),
    ),
    "sealed": dict(
        given="Ananya Siddharth Ishita Varun Nandini Rajesh Sunita Harish Pallavi Tarun Geeta Mohammed Ayesha Gurpreet Vivek Radhika Naveen Bhavna Sathish Revathi Kunal Megha Ashok Jyoti Abhishek Tanvi Prakash Usha Farhan Mary".split(),
        sur="Agarwal Menon Chatterjee Shetty Choudhury Desai Krishnan Ansari Bhat Malhotra Naidu Saxena Gill Banerjee Jain Fernandes Tiwari Subramanian Pandey Kapoor".split(),
        street="Tagore|Mount|Raja|Hospital|Hill View|Patel|Garden|School|Canal|Fort".split("|"),
        area="Tambaram|Anna Nagar|Bandra|Hadapsar|Jayanagar|Ballygunge|Gachibowli|Dwarka".split("|"),
    ),
}
KINDS = ["Road", "Street", "Nagar", "Cross", "Lane"]
SHORT = {"Road": "Rd", "Street": "St", "Nagar": "Ngr", "Cross": "Crs", "Lane": "Ln"}


def typo(r, s):
    if len(s) < 4:
        return s
    i, k = r.randrange(1, len(s) - 1), r.randrange(4)
    if k == 0:
        return s[:i] + s[i + 1 :]
    if k == 1:
        return s[:i] + s[i + 1] + s[i] + s[i + 2 :]
    if k == 2:
        return s[:i] + s[i] + s[i:]
    return s[:i] + r.choice("aeiou" if s[i].isalpha() else "0123456789") + s[i + 1 :]


def make(which, seed, n=2500, pins_per_area=3, born=(1960, 17000)):
    r, P, people = random.Random(seed), POOLS[which], []

    def phone():
        return r.choice("6789") + "".join(r.choice("0123456789") for _ in range(9))

    def dob():
        return date(born[0], 1, 1) + timedelta(days=r.randrange(born[1]))

    pins = {
        a: [str(r.randrange(110, 800)) + f"{r.randrange(1, 90):03d}" for _ in range(pins_per_area)] for a in P["area"]
    }

    def home():
        a = r.choice(P["area"])
        return dict(
            no=r.randrange(1, 300), st=r.choice(P["street"]), kind=r.choice(KINDS), area=a, pin=r.choice(pins[a])
        )

    while len(people) < n:
        h, s, ph = home(), r.choice(P["sur"]), phone()
        people.append(dict(h, g=r.choice(P["given"]), s=s, ph=ph, dob=dob()))
        if r.random() < 0.2:  # relative at the same address, half share the phone
            g = r.choice([x for x in P["given"] if x != people[-1]["g"]])
            people.append(dict(h, g=g, s=s, ph=ph if r.random() < 0.5 else phone(), dob=dob()))
    rows = []

    def emit(e, p, dup):
        p, src = dict(p), r.choice("ABC")
        g, s = p["g"], p["s"]
        num, d = p["ph"], p["dob"]
        if dup:
            if r.random() < 0.15:
                p.update(home())
            if r.random() < 0.12:
                num = phone()
            if r.random() < 0.20:
                g = typo(r, g)
            if r.random() < 0.15:
                s = typo(r, s)
            if r.random() < 0.08:
                num = typo(r, num)
        name = f"{g} {s}"
        if dup and (q := r.random()) < 0.35:
            name = f"{g[0]}. {s}" if q < 0.15 else f"{s} {g}" if q < 0.28 else f"{s} {g[0]}"
        f = {"A": "%d/%m/%Y", "B": "%m/%d/%Y", "C": "%d %b %Y"}[src]
        ds = d.strftime(f)
        if r.random() < (0.2 if dup else 0.08):
            ds = ""
        k = p["kind"] if r.random() < 0.5 else SHORT[p["kind"]]
        ad = r.choice(["{} {} {}", "No. {}, {} {}", "#{} {} {}"]).format(p["no"], p["st"], k)
        if r.random() < 0.08:
            ad = ""
        ps = r.choice(["{}", "+91 {}", "0{}", "+91-{}", "91{}"]).format(num)
        if r.random() < 0.3:
            ps = ps[:-5] + " " + ps[-5:]
        if r.random() < (0.12 if dup else 0.05):
            ps = ""
        name = r.choice([str, str, str.upper, str.lower])(name)
        rows.append(
            dict(
                entity=e,
                source=src,
                name=name,
                phone=ps,
                date_of_birth=ds,
                address=ad,
                locality=p["area"],
                pincode=p["pin"] if r.random() > 0.06 else "",
            )
        )

    for e, p in enumerate(people):
        emit(e, p, False)
        if r.random() < 0.3:
            for _ in range(r.choice([1, 1, 1, 2, 3])):
                emit(e, p, True)
    r.shuffle(rows)
    return pd.DataFrame(rows)


STUDENTS = (2003, 1100)  # born within three years, so strangers often share a name and nearly a birth date
FILES = {
    "contacts_dev": ("dev", 11, {}),
    "students_dev": ("dev", 12, {"born": STUDENTS}),
    "contacts_sealed": ("sealed", 61001, {}),
    "students_sealed": ("sealed", 61002, {"born": STUDENTS}),
}

if __name__ == "__main__":
    out = Path(__file__).parent / "data"
    out.mkdir(exist_ok=True)
    for name, (pool, seed, options) in FILES.items():
        make(pool, seed, **options).to_csv(out / f"{name}.csv", index=False)
