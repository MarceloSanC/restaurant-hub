import type { ProductWithoutRecipe, Recipe } from '@/shared/api/schema'
import { compareBytes } from '@/shared/lib/utils'
import { actorOf, authorize, tenantOf } from '../auth'
import { getDb, type MockRecipe } from '../db'
import { asObject, conflict, invalidRequest, notFound, ok, str, type MockRouter } from '../http'
import { BC, exact, ingredientOf, refuse, toIngredient, toThousandths, written } from './inventory'

/**
 * inventory — a ficha técnica do produto (Stage 9.5 do backend): do restaurante inteiro, sob
 * `manage_products`. O `PUT` troca a ficha toda sobre a versão lida (ADR 9.5.0001).
 */
function checkProduct(tenant: string, id: string | undefined): string {
  const product = getDb().products.find((p) => p.id === id && p.tenant_id === tenant)
  if (!product) throw notFound(BC, `produto não encontrado: '${id}'`, { code: 'product_not_found' })
  return product.id
}

const recipeOf = (productId: string) => getDb().recipes.find((r) => r.product_id === productId)

function toRecipe(tenant: string, productId: string, recipe: MockRecipe | undefined): Recipe {
  const quantities = new Map(recipe?.items.map((item) => [item.ingredient_id, item.quantity]))
  return {
    product_id: productId,
    version: recipe?.version ?? 0,
    items: getDb()
      .ingredients.filter((i) => i.tenant_id === tenant && quantities.has(i.id))
      .sort((a, b) => compareBytes(a.name, b.name))
      .map((i) => ({ ...toIngredient(i), quantity: written(quantities.get(i.id) ?? 0, i.measure) })),
  }
}

export function registerRecipeHandlers(router: MockRouter): void {
  router.get('/products/:productId/recipe', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const productId = checkProduct(tenant, req.params.productId)
    return ok(toRecipe(tenant, productId, recipeOf(productId)))
  })

  router.put('/products/:productId/recipe', (req) => {
    const actor = actorOf(req)
    const body = exact(req.body, ['items', 'expected_version'])
    const expected = body.expected_version
    if (!Array.isArray(body.items) || typeof expected !== 'number' || !Number.isInteger(expected) || expected < 0) throw invalidRequest()
    const lines = body.items.map((raw) => {
      const line = exact(asObject(raw), ['ingredient_id', 'quantity'])
      return { ingredient_id: str(line, 'ingredient_id'), quantity: str(line, 'quantity') }
    })
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const productId = checkProduct(tenant, req.params.productId)
    // O conteúdo antes da versão, como no backend: insumo apagado é 404 mesmo com versão velha.
    const items = lines.map((line) => {
      const ingredient = ingredientOf(tenant, line.ingredient_id)
      return { ingredient_id: ingredient.id, quantity: toThousandths(line.quantity, ingredient.measure, false) }
    })
    const repeated = items.find((item, i) => items.findIndex((other) => other.ingredient_id === item.ingredient_id) !== i)
    if (repeated) throw refuse('duplicate_recipe_ingredient', `insumo repetido na ficha técnica: '${repeated.ingredient_id}'`)
    const stored = recipeOf(productId)
    const current = stored?.version ?? 0
    if (current !== expected) {
      throw conflict(BC, `a ficha técnica mudou: versão esperada ${expected}, versão atual ${current}`, {
        code: 'recipe_version_conflict',
        expected_version: expected,
        current_version: current,
      })
    }
    const recipe: MockRecipe = { product_id: productId, items, version: current + 1 }
    const db = getDb()
    db.recipes = [...db.recipes.filter((r) => r.product_id !== productId), recipe]
    return ok(toRecipe(tenant, productId, recipe))
  })

  router.get('/products-without-recipe', (req) => {
    const actor = actorOf(req)
    authorize(actor, 'manage_products')
    const tenant = tenantOf(actor)
    const pending = getDb()
      .products.filter((p) => p.tenant_id === tenant && p.active && !recipeOf(p.id)?.items.length)
      .sort((a, b) => compareBytes(a.name, b.name) || compareBytes(a.id, b.id))
      .map<ProductWithoutRecipe>((p) => ({ product_id: p.id, name: p.name }))
    return ok(pending)
  })
}
