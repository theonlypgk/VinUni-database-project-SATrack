"""Public Hall of Fame."""
from itertools import groupby

from flask import Blueprint, render_template, request

from . import db

bp = Blueprint("public", __name__)


@bp.get("/")
def home():
    years = [r["y"] for r in db.rows(
        "public", "select distinct year(latest_month) as y from v_hall_of_fame order by y desc")]
    year = request.args.get("year", type=int)
    if year not in years:
        year = years[0] if years else None
    students = db.rows("public", """select * from v_hall_of_fame where year(latest_month) = %s
                                    order by latest_month desc, superscore desc, full_name""", (year,))
    months = [(m, list(g)) for m, g in groupby(students, key=lambda r: r["latest_month"])]
    return render_template("home.html", months=months, years=years, year=year)
