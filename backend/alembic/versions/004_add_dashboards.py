"""Add dashboards, widgets and shares tables

Revision ID: 004_dashboards
Revises: 003_leads_invites
Create Date: 2025-12-08

Creates tables for dashboard feature:
- dashboards: User dashboards
- widgets: Dashboard widgets (KPI, charts, tables)
- dashboard_shares: View-only share links
- dashboard_templates: Pre-built templates
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '004_dashboards'
down_revision: Union[str, None] = '003_leads_invites'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create dashboards table
    op.create_table(
        'dashboards',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('is_default', sa.Boolean(), nullable=True, default=False),
        sa.Column('layout', sa.JSON(), nullable=True),
        sa.Column('settings', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dashboards_id'), 'dashboards', ['id'], unique=False)
    op.create_index(op.f('ix_dashboards_user_id'), 'dashboards', ['user_id'], unique=False)

    # Create widgets table
    op.create_table(
        'widgets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('widget_type', sa.String(), nullable=False),
        sa.Column('metric_type', sa.String(), nullable=False),
        sa.Column('position_x', sa.Integer(), nullable=True, default=0),
        sa.Column('position_y', sa.Integer(), nullable=True, default=0),
        sa.Column('width', sa.Integer(), nullable=True, default=1),
        sa.Column('height', sa.Integer(), nullable=True, default=1),
        sa.Column('config', sa.JSON(), nullable=True),
        sa.Column('order', sa.Integer(), nullable=True, default=0),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['dashboard_id'], ['dashboards.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_widgets_id'), 'widgets', ['id'], unique=False)
    op.create_index(op.f('ix_widgets_dashboard_id'), 'widgets', ['dashboard_id'], unique=False)

    # Create dashboard_shares table
    op.create_table(
        'dashboard_shares',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('token', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True, default=True),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('password_hash', sa.String(), nullable=True),
        sa.Column('view_count', sa.Integer(), nullable=True, default=0),
        sa.Column('last_viewed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('created_by_user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['dashboard_id'], ['dashboards.id'], ),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dashboard_shares_id'), 'dashboard_shares', ['id'], unique=False)
    op.create_index(op.f('ix_dashboard_shares_token'), 'dashboard_shares', ['token'], unique=True)

    # Create dashboard_templates table
    op.create_table(
        'dashboard_templates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('thumbnail_url', sa.String(), nullable=True),
        sa.Column('widgets_config', sa.JSON(), nullable=False),
        sa.Column('layout', sa.JSON(), nullable=True),
        sa.Column('category', sa.String(), nullable=True, default='general'),
        sa.Column('is_active', sa.Boolean(), nullable=True, default=True),
        sa.Column('order', sa.Integer(), nullable=True, default=0),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dashboard_templates_id'), 'dashboard_templates', ['id'], unique=False)

    # Insert default templates
    op.execute("""
        INSERT INTO dashboard_templates (name, description, category, widgets_config, is_active, "order", created_at)
        VALUES 
        (
            'Visão Geral',
            'Dashboard com principais métricas financeiras consolidadas',
            'general',
            '[
                {"name": "Saldo Total", "widget_type": "kpi", "metric_type": "total_balance", "order": 0, "width": 1, "height": 1},
                {"name": "Vendas Hoje", "widget_type": "kpi", "metric_type": "sales_today", "order": 1, "width": 1, "height": 1},
                {"name": "Vendas na Semana", "widget_type": "kpi", "metric_type": "sales_week", "order": 2, "width": 1, "height": 1},
                {"name": "Ticket Médio", "widget_type": "kpi", "metric_type": "average_ticket", "order": 3, "width": 1, "height": 1},
                {"name": "Vendas por Dia", "widget_type": "line_chart", "metric_type": "sales_by_day", "order": 4, "width": 2, "height": 1},
                {"name": "Vendas por Provedor", "widget_type": "pie_chart", "metric_type": "sales_by_provider", "order": 5, "width": 1, "height": 1},
                {"name": "Últimas Transações", "widget_type": "table", "metric_type": "recent_transactions", "order": 6, "width": 3, "height": 1}
            ]',
            true,
            0,
            NOW()
        ),
        (
            'Cobranças',
            'Acompanhamento de cobranças pendentes e vencidas',
            'billing',
            '[
                {"name": "Cobranças Pendentes", "widget_type": "kpi", "metric_type": "charges_pending", "order": 0, "width": 1, "height": 1},
                {"name": "Cobranças Vencidas", "widget_type": "kpi", "metric_type": "charges_overdue", "order": 1, "width": 1, "height": 1},
                {"name": "Recebido", "widget_type": "kpi", "metric_type": "charges_received", "order": 2, "width": 1, "height": 1},
                {"name": "Lista de Pendentes", "widget_type": "table", "metric_type": "pending_charges_list", "order": 3, "width": 3, "height": 1}
            ]',
            true,
            1,
            NOW()
        ),
        (
            'Performance',
            'Métricas de desempenho e comparativos',
            'sales',
            '[
                {"name": "Vendas Hoje", "widget_type": "kpi", "metric_type": "sales_today", "order": 0, "width": 1, "height": 1},
                {"name": "Vendas na Semana", "widget_type": "kpi", "metric_type": "sales_week", "order": 1, "width": 1, "height": 1},
                {"name": "Vendas no Mês", "widget_type": "kpi", "metric_type": "sales_month", "order": 2, "width": 1, "height": 1},
                {"name": "Ticket Médio", "widget_type": "kpi", "metric_type": "average_ticket", "order": 3, "width": 1, "height": 1},
                {"name": "Evolução de Vendas", "widget_type": "line_chart", "metric_type": "sales_by_day", "order": 4, "width": 2, "height": 1},
                {"name": "Distribuição por Provedor", "widget_type": "pie_chart", "metric_type": "sales_by_provider", "order": 5, "width": 1, "height": 1}
            ]',
            true,
            2,
            NOW()
        )
    """)


def downgrade() -> None:
    op.drop_index(op.f('ix_dashboard_templates_id'), table_name='dashboard_templates')
    op.drop_table('dashboard_templates')
    
    op.drop_index(op.f('ix_dashboard_shares_token'), table_name='dashboard_shares')
    op.drop_index(op.f('ix_dashboard_shares_id'), table_name='dashboard_shares')
    op.drop_table('dashboard_shares')
    
    op.drop_index(op.f('ix_widgets_dashboard_id'), table_name='widgets')
    op.drop_index(op.f('ix_widgets_id'), table_name='widgets')
    op.drop_table('widgets')
    
    op.drop_index(op.f('ix_dashboards_user_id'), table_name='dashboards')
    op.drop_index(op.f('ix_dashboards_id'), table_name='dashboards')
    op.drop_table('dashboards')
