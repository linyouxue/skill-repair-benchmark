import java.nio.ByteBuffer
import java.nio.charset.{Charset, CodingErrorAction}
import java.time.{LocalDate, LocalDateTime, LocalTime}
import java.time.format.{DateTimeFormatter, DateTimeFormatterBuilder}
import java.time.temporal.ChronoField
import java.util.Locale

import scala.collection.concurrent.TrieMap
import scala.collection.immutable.VectorMap

import scala.collection.mutable
import scala.collection.mutable.ArrayBuffer

// ============================================================================
// Protocol-like traits (structural typing in Python)
// ============================================================================

trait Tokenizable extends Serializable {
  def toToken: String
}

trait HasLength extends Serializable {
  def length: Int
}

trait TokenProcessor[-T] extends Serializable {
  def process(item: T): Unit
}

// ============================================================================
// Token Types
// ============================================================================

sealed trait TokenType extends Serializable {
  def value: String
}

object TokenType {
  case object STRING extends TokenType { val value: String = "string" }
  case object NUMERIC extends TokenType { val value: String = "numeric" }
  case object TEMPORAL extends TokenType { val value: String = "temporal" }
  case object STRUCTURED extends TokenType { val value: String = "structured" }
  case object BINARY extends TokenType { val value: String = "binary" }
  case object NULL extends TokenType { val value: String = "null" }
}

// ============================================================================
// Core Token Classes
// ============================================================================

final case class Token(
  value: String,
  tokenType: TokenType,
  metadata: Map[String, Any] = Map.empty
) extends Serializable {

  def withMetadata(kvs: (String, Any)*): Token = copy(metadata = metadata ++ kvs)
}

// Python exposes `token.with_metadata(...)`; some consumers may prefer a helper.
object Token {
  def withMetadata(token: Token, kvs: (String, Any)*): Token = token.withMetadata(kvs: _*)
}

final class MutableTokenBatch private (
  private val buffer: ArrayBuffer[Token],
  private var processed: Boolean
) extends Serializable {

  def tokens: List[Token] = buffer.toList

  def add(token: Token): Unit = {
    if (processed) throw new IllegalStateException("Batch already processed")
    buffer += token
  }

  def markProcessed(): Unit = processed = true
}

object MutableTokenBatch {
  def empty: MutableTokenBatch = new MutableTokenBatch(ArrayBuffer.empty, processed = false)

  def apply(tokens: Seq[Token] = Seq.empty): MutableTokenBatch =
    new MutableTokenBatch(ArrayBuffer.from(tokens), processed = false)
}

// ============================================================================
// Generic Container Classes
// ============================================================================

final class TokenContainer[+T](items: Seq[T]) extends Serializable {
  private val stored: Vector[T] = items.toVector

  def getAll: Vector[T] = stored

  def mapTokens(func: T => String): List[String] = stored.iterator.map(func).toList
}

final class TokenSink[-T] extends Serializable {
  private val received: ArrayBuffer[Any] = ArrayBuffer.empty

  def receive(item: T): Unit = received += item

  def drain(): List[Any] = {
    val out = received.toList
    received.clear()
    out
  }
}

final class BivariantHandler[T](default: T) extends Serializable {
  private var current: T = default

  def get: T = current

  def set(value: T): Unit = current = value

  def transform(func: T => T): T = {
    current = func(current)
    current
  }
}

// ============================================================================
// Tokenizer Implementations
// ============================================================================

trait BaseTokenizer[-T] extends Serializable {
  def tokenize(value: T): Token

  def tokenizeBatch(values: IterableOnce[T]): Iterator[Token] = values.iterator.map(tokenize)
}

final class StringTokenizer(
  val encoding: String = "utf-8",
  normalizer: String => String = identity
) extends BaseTokenizer[Any] {

  private val charset: Charset = Charset.forName(encoding)

  private def decodeStrict(bytes: Array[Byte]): String = {
    val decoder = charset.newDecoder()
    decoder.onMalformedInput(CodingErrorAction.REPORT)
    decoder.onUnmappableCharacter(CodingErrorAction.REPORT)
    decoder.decode(ByteBuffer.wrap(bytes)).toString
  }

  override def tokenize(value: Any): Token = {
    val strValue = value match {
      case s: String => s
      case b: Array[Byte] => decodeStrict(b)
      case other =>
        throw new IllegalArgumentException(s"StringTokenizer cannot tokenize value: ${String.valueOf(other)}")
    }

    Token(normalizer(strValue), TokenType.STRING)
  }
}

final class NumericTokenizer(
  val precision: Int = 6,
  val formatOptions: Map[String, Any] = Map.empty
) extends BaseTokenizer[Any] {

  import java.math.{BigDecimal => JBigDecimal, RoundingMode}

  private def formatFixedDecimal(value: JBigDecimal): String =
    value.setScale(precision, RoundingMode.HALF_EVEN).toPlainString

  private def formatFixedDouble(value: Double): String = {
    if (java.lang.Double.isNaN(value)) "nan"
    else if (value == Double.PositiveInfinity) "inf"
    else if (value == Double.NegativeInfinity) "-inf"
    else formatFixedDecimal(new JBigDecimal(value))
  }

  private def pythonOriginalTypeName(value: Any): String = value match {
    case _: scala.math.BigDecimal | _: java.math.BigDecimal => "Decimal"
    case _: Double | _: Float => "float"
    case _: Byte | _: Short | _: Int | _: Long | _: BigInt => "int"
    case n: java.lang.Number if n.getClass.getSimpleName != null => n.getClass.getSimpleName
    case other => other.getClass.getSimpleName
  }

  override def tokenize(value: Any): Token = {
    val (strValue, originalType) = value match {
      case bd: scala.math.BigDecimal => (formatFixedDecimal(bd.bigDecimal), pythonOriginalTypeName(bd))
      case bd: java.math.BigDecimal => (formatFixedDecimal(bd), pythonOriginalTypeName(bd))
      case d: Double => (formatFixedDouble(d), pythonOriginalTypeName(d))
      case f: Float => (formatFixedDouble(f.toDouble), pythonOriginalTypeName(f))
      case i: Int => (i.toString, pythonOriginalTypeName(i))
      case l: Long => (l.toString, pythonOriginalTypeName(l))
      case s: Short => (s.toString, pythonOriginalTypeName(s))
      case b: Byte => (b.toString, pythonOriginalTypeName(b))
      case bi: BigInt => (bi.toString, pythonOriginalTypeName(bi))
      case other =>
        throw new IllegalArgumentException(s"NumericTokenizer cannot tokenize value: ${String.valueOf(other)}")
    }

    Token(strValue, TokenType.NUMERIC, Map("original_type" -> originalType))
  }
}

final class TemporalTokenizer(val formatStr: Option[String] = None) extends BaseTokenizer[Any] {

  override def tokenize(value: Any): Token = {
    val fmt = formatStr.getOrElse {
      value match {
        case _: LocalDateTime => TemporalTokenizer.ISO_FORMAT
        case _: LocalDate => TemporalTokenizer.DATE_FORMAT
        case other =>
          throw new IllegalArgumentException(s"TemporalTokenizer cannot tokenize value: ${String.valueOf(other)}")
      }
    }

    val formatter = TemporalTokenizer.formatterFor(fmt)

    val rendered = value match {
      case dt: LocalDateTime => dt.format(formatter)
      case d: LocalDate => LocalDateTime.of(d, LocalTime.MIDNIGHT).format(formatter)
      case other =>
        throw new IllegalArgumentException(s"TemporalTokenizer cannot tokenize value: ${String.valueOf(other)}")
    }

    Token(rendered, TokenType.TEMPORAL)
  }
}

object TemporalTokenizer {
  val ISO_FORMAT: String = "%Y-%m-%dT%H:%M:%S"
  val DATE_FORMAT: String = "%Y-%m-%d"

  private val formatterCache: TrieMap[String, DateTimeFormatter] = TrieMap.empty

  def formatterFor(pythonStrftime: String): DateTimeFormatter =
    formatterCache.getOrElseUpdate(pythonStrftime, buildFormatter(pythonStrftime))

  private def buildFormatter(pythonStrftime: String): DateTimeFormatter = {
    val builder = new DateTimeFormatterBuilder

    var i = 0
    while (i < pythonStrftime.length) {
      val ch = pythonStrftime.charAt(i)
      if (ch == '%') {
        if (i + 1 >= pythonStrftime.length) {
          throw new IllegalArgumentException(s"Dangling % in format: '$pythonStrftime'")
        }

        val directive = pythonStrftime.charAt(i + 1)
        directive match {
          case '%' => builder.appendLiteral('%')
          case 'Y' => builder.appendValue(ChronoField.YEAR, 4)
          case 'm' => builder.appendValue(ChronoField.MONTH_OF_YEAR, 2)
          case 'd' => builder.appendValue(ChronoField.DAY_OF_MONTH, 2)
          case 'H' => builder.appendValue(ChronoField.HOUR_OF_DAY, 2)
          case 'M' => builder.appendValue(ChronoField.MINUTE_OF_HOUR, 2)
          case 'S' => builder.appendValue(ChronoField.SECOND_OF_MINUTE, 2)
          case 'f' => builder.appendValue(ChronoField.MICRO_OF_SECOND, 6)
          case other =>
            throw new IllegalArgumentException(
              s"Unsupported strftime directive '%$other' in format '$pythonStrftime'"
            )
        }
        i += 2
      } else {
        builder.appendLiteral(ch)
        i += 1
      }
    }

    builder.toFormatter(Locale.ROOT)
  }
}

// ============================================================================
// Advanced: Union Types and Runtime Dispatch
// ============================================================================

final class UniversalTokenizer extends Serializable {
  private val stringTokenizer = new StringTokenizer()
  private val numericTokenizer = new NumericTokenizer()
  private val temporalTokenizer = new TemporalTokenizer()

  def tokenize(value: Any): Token = value match {
    case null => Token("NULL", TokenType.NULL)

    case tokenizable: Tokenizable =>
      Token(tokenizable.toToken, TokenType.STRUCTURED)

    case s: String => stringTokenizer.tokenize(s)
    case b: Array[Byte] => stringTokenizer.tokenize(b)

    case bd: scala.math.BigDecimal => numericTokenizer.tokenize(bd)
    case bd: java.math.BigDecimal => numericTokenizer.tokenize(bd)
    case i: Int => numericTokenizer.tokenize(i)
    case l: Long => numericTokenizer.tokenize(l)
    case s: Short => numericTokenizer.tokenize(s)
    case b: Byte => numericTokenizer.tokenize(b)
    case f: Float => numericTokenizer.tokenize(f)
    case d: Double => numericTokenizer.tokenize(d)
    case bi: BigInt => numericTokenizer.tokenize(bi)

    case dt: LocalDateTime => temporalTokenizer.tokenize(dt)
    case d: LocalDate => temporalTokenizer.tokenize(d)

    case other => Token(other.toString, TokenType.STRING, Map("fallback" -> true))
  }
}

// ============================================================================
// Complex Nested Generics
// ============================================================================

final class TokenRegistry[T] extends Serializable {
  private val registry: mutable.Map[String, TokenContainer[T]] = mutable.Map.empty
  private val handlers: ArrayBuffer[T => Option[Token]] = ArrayBuffer.empty

  def register(key: String, container: TokenContainer[T]): Unit = registry.update(key, container)

  def addHandler(handler: T => Option[Token]): Unit = handlers += handler

  def process(key: String): List[Option[Token]] =
    registry.get(key).toList.flatMap { container =>
      container.getAll.iterator.map { item =>
        handlers.iterator
          .map(h => h(item))
          .collectFirst { case Some(t) => t }
      }.toList
    }
}

// ============================================================================
// Higher-Kinded Type Simulation (ported literally, not as Option)
// ============================================================================

class TokenFunctor[T](private val underlying: T) extends Serializable {
  protected def value: T = underlying

  def map[B](func: T => B): TokenFunctor[B] = new TokenFunctor(func(underlying))

  def flatMap[B](func: T => TokenFunctor[B]): TokenFunctor[B] = func(underlying)

  def getOrElse(default: => T): T = if (underlying == null) default else underlying
}

final class TokenMonad[T](underlying: T) extends TokenFunctor[T](underlying) {
  def ap[B](funcWrapped: TokenMonad[T => B]): TokenMonad[B] = new TokenMonad(funcWrapped.value.apply(value))
}

object TokenMonad {
  def pure[T](value: T): TokenMonad[T] = new TokenMonad(value)
}

// ============================================================================
// JSON Structure Tokenization (self-contained ADT + renderer)
// ============================================================================

sealed trait JsonValue extends Serializable

object JsonValue {
  final case class JsString(value: String) extends JsonValue
  final case class JsNumber(value: BigDecimal) extends JsonValue
  final case class JsBoolean(value: Boolean) extends JsonValue
  case object JsNull extends JsonValue
  final case class JsArray(items: Vector[JsonValue]) extends JsonValue
  final case class JsObject(fields: VectorMap[String, JsonValue]) extends JsonValue

  def fromAny(value: Any): JsonValue = value match {
    case v: JsonValue => v
    case null => JsNull
    case s: String => JsString(s)
    case b: Boolean => JsBoolean(b)
    case i: Int => JsNumber(BigDecimal(i))
    case l: Long => JsNumber(BigDecimal(l))
    case d: Double => JsNumber(BigDecimal(d))
    case f: Float => JsNumber(BigDecimal(f.toDouble))
    case bd: BigDecimal => JsNumber(bd)
    case bd: java.math.BigDecimal => JsNumber(BigDecimal(bd))
    case bi: BigInt => JsNumber(BigDecimal(bi))

    case m: Map[_, _] =>
      val fields = VectorMap.from(m.iterator.collect { case (k: String, v) => k -> fromAny(v) })
      JsObject(fields)

    case seq: Seq[_] => JsArray(seq.iterator.map(fromAny).toVector)
    case it: Iterable[_] => JsArray(it.iterator.map(fromAny).toVector)

    case other => JsString(other.toString)
  }

  private def escapeJsonString(value: String): String = {
    val sb = new StringBuilder(value.length + 16)
    value.foreach {
      case '"' => sb.append("\\\"")
      case '\\' => sb.append("\\\\")
      case '\b' => sb.append("\\b")
      case '\f' => sb.append("\\f")
      case '\n' => sb.append("\\n")
      case '\r' => sb.append("\\r")
      case '\t' => sb.append("\\t")
      case c if c < ' ' => sb.append(f"\\u${c.toInt}%04x")
      case c if c > 0x7f => sb.append(f"\\u${c.toInt}%04x")
      case c => sb.append(c)
    }
    sb.toString
  }

  def render(value: JsonValue, pretty: Boolean, indent: Int = 2): String = {
    if (!pretty) renderCompact(value)
    else renderPretty(value, indent = indent)
  }

  private def renderCompact(value: JsonValue): String = value match {
    case JsNull => "null"
    case JsBoolean(b) => if (b) "true" else "false"
    case JsNumber(n) => n.bigDecimal.toPlainString
    case JsString(s) => "\"" + escapeJsonString(s) + "\""
    case JsArray(items) => items.iterator.map(renderCompact).mkString("[", ", ", "]")
    case JsObject(fields) =>
      fields.iterator
        .map { case (k, v) => "\"" + escapeJsonString(k) + "\": " + renderCompact(v) }
        .mkString("{", ", ", "}")
  }

  private def renderPretty(value: JsonValue, indent: Int): String = {
    def loop(v: JsonValue, depth: Int): String = {
      val pad = " " * (depth * indent)
      val nextPad = " " * ((depth + 1) * indent)

      v match {
        case JsNull | JsBoolean(_) | JsNumber(_) | JsString(_) => renderCompact(v)

        case JsArray(items) if items.isEmpty => "[]"
        case JsArray(items) =>
          val rendered = items.iterator.map(it => nextPad + loop(it, depth + 1)).mkString(",\n")
          s"[\n$rendered\n$pad]"

        case JsObject(fields) if fields.isEmpty => "{}"
        case JsObject(fields) =>
          val rendered = fields.iterator
            .map { case (k, vv) => nextPad + "\"" + escapeJsonString(k) + "\": " + loop(vv, depth + 1) }
            .mkString(",\n")
          s"{\n$rendered\n$pad}"
      }
    }

    loop(value, depth = 0)
  }
}

final class JsonTokenizer(val pretty: Boolean = false) extends Serializable {
  def tokenize(value: JsonValue): Token = {
    val jsonStr = JsonValue.render(value, pretty = pretty)
    Token(jsonStr, TokenType.STRUCTURED, Map("json" -> true))
  }

  def tokenizeAny(value: Any): Token = tokenize(JsonValue.fromAny(value))

  def tokenizePath(value: JsonValue, path: String): Option[Token] = {
    val parts = path.split("\\.", -1).toList

    val atPath: Option[JsonValue] = parts.foldLeft(Option(value)) { (currentOpt, part) =>
      currentOpt.flatMap {
        case JsonValue.JsObject(fields) => fields.get(part)
        case JsonValue.JsArray(items) if part.nonEmpty && part.forall(c => c >= '0' && c <= '9') =>
          part.toIntOption.flatMap(items.lift)
        case _ => None
      }
    }

    atPath.map(tokenize)
  }
}

// ============================================================================
// Whitespace Tokenizer - Basic Text Tokenization
// ============================================================================

final class WhitespaceTokenizer(
  val lowercase: Boolean = false,
  val minLength: Int = 0,
  val maxLength: Option[Int] = None,
  val stripPunctuation: Boolean = false
) extends Serializable {

  private val punctuation: Set[Char] = ".,!?:;'\"()[]{}".toSet
  private val wordRegex = """(?U)[^\s\x1C-\x1F]+""".r

  private def codePointLength(s: String): Int = s.codePointCount(0, s.length)

  private def truncateByCodePoints(s: String, max: Int): String = {
    if (max <= 0) ""
    else {
      val len = codePointLength(s)
      if (len <= max) s
      else {
        val end = s.offsetByCodePoints(0, max)
        s.substring(0, end)
      }
    }
  }

  private def stripPunct(word: String): String = {
    var start = 0
    var end = word.length

    while (start < end && punctuation.contains(word.charAt(start))) start += 1
    while (end > start && punctuation.contains(word.charAt(end - 1))) end -= 1

    word.substring(start, end)
  }

  private def processToken(word: String): Option[String] = {
    val stripped = if (stripPunctuation) stripPunct(word) else word
    val cased = if (lowercase) stripped.toLowerCase(Locale.ROOT) else stripped

    if (codePointLength(cased) < minLength) None
    else {
      val truncated = maxLength match {
        case Some(max) if codePointLength(cased) > max => truncateByCodePoints(cased, max)
        case _ => cased
      }
      Option(truncated).filter(_.nonEmpty)
    }
  }

  def tokenize(text: String): List[Token] = {
    val out = List.newBuilder[Token]

    var index = 0
    wordRegex.findAllMatchIn(text).foreach { m =>
      val word = m.matched
      processToken(word).foreach { processed =>
        out += Token(
          value = processed,
          tokenType = TokenType.STRING,
          metadata = Map("position" -> index, "original" -> word)
        )
      }
      index += 1
    }

    out.result()
  }

  def tokenizeToStrings(text: String): List[String] = tokenize(text).map(_.value)

  /**
    * Returns (token, startPos, endPos) where positions are Python-like code point offsets.
    */
  def tokenizeWithPositions(text: String): List[(String, Int, Int)] = {
    val out = List.newBuilder[(String, Int, Int)]

    var index = 0
    var prevEndUtf16 = 0
    var prevEndCodePoint = 0

    wordRegex.findAllMatchIn(text).foreach { m =>
      val word = m.matched
      val startUtf16 = m.start
      val endUtf16 = m.end

      val gapCodePoints = text.codePointCount(prevEndUtf16, startUtf16)
      val startCodePoint = prevEndCodePoint + gapCodePoints
      val wordCodePoints = text.codePointCount(startUtf16, endUtf16)
      val endCodePoint = startCodePoint + wordCodePoints

      processToken(word).foreach { processed =>
        out += ((processed, startCodePoint, endCodePoint))
      }

      prevEndUtf16 = endUtf16
      prevEndCodePoint = endCodePoint
      index += 1
    }

    out.result()
  }

  def countTokens(text: String): Int = tokenize(text).length
}

// ============================================================================
// Builder Pattern with Fluent Interface
// ============================================================================

final class TokenizerBuilder[T] extends Serializable {
  private val normalizers: ArrayBuffer[String => String] = ArrayBuffer.empty
  private val validators: ArrayBuffer[T => Boolean] = ArrayBuffer.empty
  private val metadata: mutable.Map[String, Any] = mutable.Map.empty

  def withNormalizer(normalizer: String => String): TokenizerBuilder[T] = {
    normalizers += normalizer
    this
  }

  def withValidator(validator: T => Boolean): TokenizerBuilder[T] = {
    validators += validator
    this
  }

  def withMetadata(kvs: (String, Any)*): TokenizerBuilder[T] = {
    metadata ++= kvs
    this
  }

  def build(): T => Token = {
    val normalizersSnapshot = normalizers.toVector
    val validatorsSnapshot = validators.toVector
    val metadataSnapshot = metadata.toMap

    new (T => Token) with Serializable {
      override def apply(value: T): Token = {
        validatorsSnapshot.foreach { validator =>
          if (!validator(value)) {
            throw new IllegalArgumentException(s"Validation failed for $value")
          }
        }

        val normalized = normalizersSnapshot.foldLeft(value.toString) { (s, n) => n(s) }
        Token(normalized, TokenType.STRING, metadataSnapshot)
      }
    }
  }
}

// ============================================================================
// Convenience functions (Scala 2 needs an object for top-level defs)
// ============================================================================

object Tokenizer extends Serializable {
  private val universal: UniversalTokenizer = new UniversalTokenizer

  def tokenize(value: Any): Token = universal.tokenize(value)

  def tokenizeBatch(values: IterableOnce[Any]): Iterator[Token] = values.iterator.map(universal.tokenize)

  def toToken(value: Tokenizable): String = value.toToken

  def withMetadata(token: Token, kvs: (String, Any)*): Token = token.withMetadata(kvs: _*)
}
