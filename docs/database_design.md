# Diseño de Base de Datos NoSQL (MongoDB)

## Contexto

Este documento traduce el modelo Entidad-Relación (HOGAR, USUARIO, LISTA, GASTO, CATEGORÍA) a un esquema de colecciones para MongoDB, aplicando criterios de embebido vs. referencia según los patrones de lectura/escritura esperados.

## Criterio de diseño

- **1:N** donde el lado "N" casi siempre se consulta dentro de su padre → referenciar con el `_id` del padre en el documento hijo.
- **N:M** → array de referencias, o subdocumentos si la relación tiene atributos propios (como el monto que paga cada usuario en un gasto).
- **Relaciones N:M redundantes en ambos sentidos** → se guardan **solo en un lado** para evitar duplicación e inconsistencias. En este caso, la relación HOGAR–USUARIO se guarda únicamente en `users`, como array de hogares. La colección `homes` no mantiene lista de miembros.
- **Catálogos pequeños y estables** (categorías) → colección aparte referenciada, para poder editarlas sin tocar todos los gastos.

---

## Colecciones

### `users`

```json
{
  "_id": ObjectId("u1"),
  "name": "Ana",
  "email": "ana@mail.com",
  "homes": [ObjectId("h1"), ObjectId("h2")]
}
```

- `homes`: array con los `_id` de los hogares a los que pertenece el usuario (N:M PERTENECE).
- Esta es la **única** fuente de verdad de la relación hogar-usuario. `homes` no guarda ninguna referencia inversa a sus miembros.

### `homes`

```json
{
  "_id": ObjectId("h1"),
  "name": "Piso Centro"
}
```

- Sin campo de miembros. Para saber "qué usuarios pertenecen a este hogar" se consulta `users` filtrando por `homes: h1` (ver sección de consultas).

### `lists`

```json
{
  "_id": ObjectId("l1"),
  "name": "Compra semanal",
  "home_id": ObjectId("h1")
}
```

- `home_id`: referencia 1:N — una lista pertenece a un único hogar.

### `categories`

```json
{
  "_id": ObjectId("c1"),
  "name": "Comida"
}
```

### `expenses`

```json
{
  "_id": ObjectId("g1"),
  "description": "Supermercado",
  "total": 45.30,
  "date": ISODate("2026-07-10"),
  "list_id": ObjectId("l1"),
  "categories": [ObjectId("c1")],
  "paid_by": ObjectId("u1"),
  "divided_by": [
    { "user_id": ObjectId("u1"), "total": 22.65 },
    { "user_id": ObjectId("u2"), "total": 22.65 }
  ]
}
```

- `list_id`: referencia N:1 — un gasto pertenece a una lista.
- `categories`: referencia N:M — un gasto puede tener varias categorías (catálogo compartido).
- `paid_by`: referencia 1:N (relación PAGA) — un usuario paga, puede pagar muchos gastos.
- `divided_by`: subdocumento embebido para la relación N:M "DIVIDIDO EN", ya que tiene un atributo propio (el monto que corresponde a cada usuario) y siempre se consulta junto al gasto.

---

## Por qué la relación hogar-usuario va solo en `users`

En un N:M bidireccional, guardar el array en ambos documentos duplica la información y obliga a mantener sincronizados dos arrays con cada alta/baja de un miembro (riesgo de inconsistencia). Al guardarla solo en `users`:

- Añadir o quitar a alguien de un hogar es **una sola escritura** (`$push`/`$pull` sobre `users.homes`).
- `homes` queda como colección ligera, sin necesidad de actualizarse cuando cambian los miembros.
- El coste es que "listar miembros de un hogar" requiere una consulta sobre `users` en vez de leer un array directo — aceptable si esa consulta no es la más frecuente, y se resuelve con un índice.

---

## Índices recomendados

```js
db.users.createIndex({ homes: 1 })
db.lists.createIndex({ home_id: 1 })
db.expenses.createIndex({ list_id: 1 })
db.expenses.createIndex({ paid_by: 1 })
db.expenses.createIndex({ "divided_by.user_id": 1 })
db.expenses.createIndex({ categories: 1 })
```

El índice `users.homes` es el que hace eficiente la consulta inversa (miembros de un hogar), compensando no tener el array en `homes`.

---

## Consultas típicas

**Miembros de un hogar** (relación inversa, ya que no está en `homes`):
```js
db.users.find({ homes: ObjectId("h1") })
```

**Hogares de un usuario** (directa):
```js
db.users.findOne({ _id: ObjectId("u1") }, { homes: 1 })
```

**Gastos de una lista:**
```js
db.expenses.find({ list_id: ObjectId("l1") })
```

**Total que debe cada usuario en un hogar** (agregación):
```js
db.expenses.aggregate([
  { $lookup: { from: "lists", localField: "list_id", foreignField: "_id", as: "list" } },
  { $unwind: "$list" },
  { $match: { "list.home_id": ObjectId("h1") } },
  { $unwind: "$divided_by" },
  { $group: { _id: "$divided_by.user_id", total: { $sum: "$divided_by.total" } } }
])
```

**Gastos por categoría:**
```js
db.expenses.aggregate([
  { $unwind: "$categories" },
  { $group: { _id: "$categories", total: { $sum: "$total" }, quantity: { $sum: 1 } } }
])
```
