"""Binds the ``graphql/*.graphqls`` schema files (unchanged from the earlier backend) to resolvers."""

from __future__ import annotations

from pathlib import Path

from ariadne import MutationType, ObjectType, QueryType, load_schema_from_path, make_executable_schema
from graphql import GraphQLResolveInfo, GraphQLSchema

from bookingapp import analysis, categories, dashboard, transactions
from bookingapp.db import Database
from bookingapp.importing import service as importing
from bookingapp.scalars import SCALARS

SCHEMA_DIR = Path(__file__).parent / "graphql"

query = QueryType()
mutation = MutationType()
transaction_type = ObjectType("Transaction")


def _db(info: GraphQLResolveInfo) -> Database:
    return info.context["db"]


@query.field("categories")
def resolve_categories(_, info):
    return categories.all_by_name(_db(info))


@query.field("transactions")
def resolve_transactions(_, info, month, type=None):
    return transactions.list_month(_db(info), month, type)


@query.field("transaction")
def resolve_transaction(_, info, id):
    return transactions.get(_db(info), id)


@query.field("dashboard")
def resolve_dashboard(_, info, month):
    return dashboard.for_month(_db(info), month)


@query.field("yearSummary")
def resolve_year_summary(_, info, year):
    return dashboard.for_year(_db(info), year)


@query.field("spendingAnalysis")
def resolve_spending_analysis(_, info, month):
    return analysis.for_month(_db(info), month)


@query.field("previewImport")
def resolve_preview_import(_, info, csv):
    return importing.preview(_db(info), csv)


@mutation.field("createTransaction")
def resolve_create(_, info, input):
    return transactions.create(_db(info), input)


@mutation.field("updateTransaction")
def resolve_update(_, info, id, input):
    return transactions.update(_db(info), id, input)


@mutation.field("deleteTransaction")
def resolve_delete(_, info, id):
    return transactions.delete(_db(info), id)


@mutation.field("importTransactions")
def resolve_import(_, info, input):
    return importing.import_all(_db(info), input)


@transaction_type.field("category")
def resolve_transaction_category(entry, info):
    """Loads all categories once per request instead of one query per row."""
    cache = info.context.setdefault("categories_by_id", None)
    if cache is None:
        cache = info.context["categories_by_id"] = categories.by_id(_db(info))
    return cache[entry["categoryId"]]


def build_schema() -> GraphQLSchema:
    return make_executable_schema(load_schema_from_path(SCHEMA_DIR), query, mutation, transaction_type, *SCALARS)
