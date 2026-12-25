package tokenizer

import java.nio.charset.Charset
import java.time.{LocalDate, LocalDateTime}
import java.time.format.DateTimeFormatter
import java.util.Locale

import scala.collection.mutable

import io.circe.{Json, Printer}

// ============================================================================
// Protocol-like traits (structural typing)
// ============================================================================

trait Tokenizable {
  def toToken: String
}

trait HasLength {
  def length: Int
}

trait TokenProcessor[-T] {
  def process(item: T): Unit
}

// ============================================================================
// Enums and Constants
// ============================================================================

sealed trait TokenType {
  def value: String
}

object TokenType {
  case object STRING extends TokenType { override val value: String = "string" }
  case object NUMERIC extends TokenType { override val value: String = "numeric" }
  case object TEMPORAL extends TokenType { override val value: String = "temporal" }
  case object STRUCTURED extends TokenType { override val value: String = "structured" }
  case object BINARY extends TokenType { override val value: String = "binary" }
  case object NULL extends TokenType { override val value: String = "null" }
}

// ============================================================================
// Core Token Classes
// ============================================================================

final case class Token(
  value: String,
  tokenType: TokenType,
  metadata: Map[String, Any] = Map.empty
) {
  def withMetadata(kvs: (String, Any)*): Token =
    copy(metadata = metadata ++ kvs.toMap)
}

final class MutableTokenBatch(
  val tokens: mutable.ListBuffer[Token] = mutable.ListBuffer.empty
) {
  private var processed: Boolean = false

  def add(token: Token): Unit = {
    if (processed) throw new RuntimeException("Batch already processed")
    tokens += token
  }

  def markProcessed(): Unit = {
    processed = true
  }
}

// ============================================================================
// Generic Container Classes
// ============================================================================

final class TokenContainer[+T](items: Seq[T]) {
  private val stored: Vector[T] = items.toVector

  def getAll: Vector[T] = stored

  def mapTokens(func: T => String): List[String] = stored.map(func).toList

  def size: Int = stored.size
}

final class TokenSink[-T]() {
  private val received: mutable.ListBuffer[Any] = mutable.ListBuffer.empty

  def receive(item: T): Unit = received += item

  def drain(): List[Any] = {
    val result = received.toList
    received.clear()
    result
  }
}

final class BivariantHandler[T](default: T) {
  private var value: T = default

  def get: T = value

  def set(v: T): Unit = {
    value = v
  }

  def transform(func: T => T): T = {
    value = func(value)
    value
  }
}

// ============================================================================
// Tokenizer Implementations
// ============================================================================

abstract class BaseTokenizer[-T] {
  def tokenize(value: T): Token

  def tokenizeBatch(values: Iterable[T]): Iterator[Token] =
    values.iterator.map(tokenize)
}

final class StringTokenizer(
  encoding: String = "UTF-8",
  normalizer: String => String = identity
) {
  private val charset = Charset.forName(encoding)

  def tokenize(value: String): Token =
    Token(normalizer(value), TokenType.STRING)

  def tokenize(value: Array[Byte]): Token =
    tokenize(new String(value, charset))
}

final class NumericTokenizer(
  precision: Int = 6,
  formatOptions: Map[String, Any] = Map.empty
) extends BaseTokenizer[AnyVal] {

  private def formatDouble(d: Double): String =
    String.format(Locale.US, s"%.${precision}f", java.lang.Double.valueOf(d))

  override def tokenize(value: AnyVal): Token = {
    val (stringValue, originalType) = value match {
      case d: Double => (formatDouble(d), "float")
      case f: Float => (formatDouble(f.toDouble), "float")
      case i: Int => (i.toString, "int")
      case l: Long => (l.toString, "int")
      case s: Short => (s.toString, "int")
      case b: Byte => (b.toString, "int")
      case other => (other.toString, other.getClass.getSimpleName)
    }

    Token(stringValue, TokenType.NUMERIC, Map("original_type" -> originalType) ++ formatOptions)
  }

  def tokenizeDecimal(value: BigDecimal): Token = {
    val scaled = value.bigDecimal.setScale(precision, java.math.RoundingMode.HALF_UP)
    Token(scaled.toPlainString, TokenType.NUMERIC, Map("original_type" -> "Decimal") ++ formatOptions)
  }
}

final class TemporalTokenizer(formatStr: Option[String] = None) {
  private val isoFormat = "yyyy-MM-dd'T'HH:mm:ss"
  private val dateFormat = "yyyy-MM-dd"

  def tokenize(value: LocalDateTime): Token = {
    val fmt = formatStr.getOrElse(isoFormat)
    val formatter = DateTimeFormatter.ofPattern(fmt)
    Token(value.format(formatter), TokenType.TEMPORAL)
  }

  def tokenize(value: LocalDate): Token = {
    val fmt = formatStr.getOrElse(dateFormat)
    val formatter = DateTimeFormatter.ofPattern(fmt)
    Token(value.format(formatter), TokenType.TEMPORAL)
  }
}

// ============================================================================
// Advanced: Union-like dispatch via overloading + Any
// ============================================================================

final class UniversalTokenizer {
  private val stringTokenizer = new StringTokenizer()
  private val numericTokenizer = new NumericTokenizer()
  private val temporalTokenizer = new TemporalTokenizer()

  def tokenizeNull: Token = Token("NULL", TokenType.NULL)

  def tokenize(value: String): Token = stringTokenizer.tokenize(value)

  def tokenize(value: Array[Byte]): Token = stringTokenizer.tokenize(value)

  def tokenize(value: Int): Token = numericTokenizer.tokenize(value)

  def tokenize(value: Long): Token = numericTokenizer.tokenize(value)

  def tokenize(value: Double): Token = numericTokenizer.tokenize(value)

  def tokenize(value: Float): Token = numericTokenizer.tokenize(value)

  def tokenize(value: BigDecimal): Token = numericTokenizer.tokenizeDecimal(value)

  def tokenize(value: LocalDateTime): Token = temporalTokenizer.tokenize(value)

  def tokenize(value: LocalDate): Token = temporalTokenizer.tokenize(value)

  def tokenize(value: Tokenizable): Token =
    Token(value.toToken, TokenType.STRUCTURED)

  def tokenize(value: Any): Token =
    Option(value) match {
      case None => tokenizeNull
      case Some(v) =>
        v match {
          case t: Tokenizable => tokenize(t)
          case s: String => tokenize(s)
          case bytes: Array[Byte] => tokenize(bytes)
          case bd: BigDecimal => tokenize(bd)
          case i: Int => tokenize(i)
          case l: Long => tokenize(l)
          case d: Double => tokenize(d)
          case f: Float => tokenize(f)
          case dt: LocalDateTime => tokenize(dt)
          case date: LocalDate => tokenize(date)
          case other => Token(other.toString, TokenType.STRING, Map("fallback" -> true))
        }
    }
}


// ============================================================================
// Complex Nested Generics
// ============================================================================

final class TokenRegistry[T] {
  private val registry: mutable.Map[String, TokenContainer[T]] = mutable.Map.empty
  private val handlers: mutable.ListBuffer[T => Option[Token]] = mutable.ListBuffer.empty

  def register(key: String, container: TokenContainer[T]): Unit = {
    registry.update(key, container)
  }

  def addHandler(handler: T => Option[Token]): Unit = {
    handlers += handler
  }

  def process(key: String): List[Option[Token]] = {
    registry.get(key) match {
      case None => List.empty
      case Some(container) =>
        container.getAll.toList.map { item =>
          handlers.iterator
            .map(h => h(item))
            .collectFirst { case Some(t) => t }
        }
    }
  }
}

// ============================================================================
// Functor / Monad simulation (now natural in Scala)
// ============================================================================

class TokenFunctor[T](private val underlying: T) {
  def map[U](func: T => U): TokenFunctor[U] = new TokenFunctor(func(underlying))

  def flatMap[U](func: T => TokenFunctor[U]): TokenFunctor[U] = func(underlying)

  def getOrElse(default: => T): T = if (underlying == null) default else underlying

  def get: T = underlying
}

object TokenMonad {
  def pure[T](value: T): TokenMonad[T] = new TokenMonad(value)
}

final class TokenMonad[T](value: T) extends TokenFunctor[T](value) {
  def ap[U](funcWrapped: TokenMonad[T => U]): TokenMonad[U] =
    TokenMonad.pure(funcWrapped.get.apply(get))
}

// ============================================================================
// JSON Structure Tokenization
// ============================================================================

final class JsonTokenizer(pretty: Boolean = false) {
  private val printer: Printer = if (pretty) Printer.spaces2 else Printer.noSpaces

  def tokenize(value: Json): Token = {
    val jsonStr = printer.print(value)
    Token(jsonStr, TokenType.STRUCTURED, Map("json" -> true))
  }

  def tokenizePath(value: Json, path: String): Option[Token] = {
    val parts = path.split("\\.").toList.filter(_.nonEmpty)

    def step(current: Json, remaining: List[String]): Option[Json] = remaining match {
      case Nil => Some(current)
      case head :: tail =>
        current.asObject.flatMap(_.apply(head)) match {
          case Some(next) => step(next, tail)
          case None =>
            current.asArray match {
              case Some(arr) if head.forall(_.isDigit) =>
                val idx = head.toInt
                if (idx >= 0 && idx < arr.size) step(arr(idx), tail) else None
              case _ => None
            }
        }
    }

    step(value, parts).map(tokenize)
  }
}

// ============================================================================
// Whitespace Tokenizer - Basic Text Tokenization
// ============================================================================

final class WhitespaceTokenizer(
  lowercase: Boolean = false,
  minLength: Int = 0,
  maxLength: Option[Int] = None,
  stripPunctuation: Boolean = false
) {
  private val punctuation: Set[Char] = ".,!?;:'\"()[]{}".toSet

  private def stripPunct(word: String): String = {
    val leftStripped = word.dropWhile(punctuation.contains)
    leftStripped.reverse.dropWhile(punctuation.contains).reverse
  }

  private def processToken(word: String): Option[String] = {
    val stripped = if (stripPunctuation) stripPunct(word) else word
    val cased = if (lowercase) stripped.toLowerCase(Locale.ROOT) else stripped

    if (cased.length < minLength) None
    else {
      val truncated = maxLength match {
        case Some(m) if cased.length > m => cased.take(m)
        case _ => cased
      }

      Option(truncated).filter(_.nonEmpty)
    }
  }

  def tokenize(text: String): List[Token] = {
    val words = text.split("\\s+").toList.filter(_.nonEmpty)

    words.zipWithIndex.flatMap { case (word, i) =>
      processToken(word).map { processed =>
        Token(processed, TokenType.STRING, Map("position" -> i, "original" -> word))
      }
    }
  }

  def tokenizeToStrings(text: String): List[String] = tokenize(text).map(_.value)

  def tokenizeWithPositions(text: String): List[(String, Int, Int)] = {
    val words = text.split("\\s+").toList.filter(_.nonEmpty)

    val out = mutable.ListBuffer.empty[(String, Int, Int)]
    var currentPos = 0

    words.foreach { word =>
      val start = text.indexOf(word, currentPos)
      val end = start + word.length

      processToken(word).foreach { processed =>
        out += ((processed, start, end))
      }

      currentPos = end
    }

    out.toList
  }

  def countTokens(text: String): Int = tokenize(text).length
}

// ============================================================================
// Builder Pattern with Fluent Interface
// ============================================================================

final case class TokenizerBuilder[T](
  normalizers: Vector[String => String] = Vector.empty,
  validators: Vector[T => Boolean] = Vector.empty,
  metadata: Map[String, Any] = Map.empty
) {
  def withNormalizer(normalizer: String => String): TokenizerBuilder[T] =
    copy(normalizers = normalizers :+ normalizer)

  def withValidator(validator: T => Boolean): TokenizerBuilder[T] =
    copy(validators = validators :+ validator)

  def withMetadata(kvs: (String, Any)*): TokenizerBuilder[T] =
    copy(metadata = metadata ++ kvs.toMap)

  def build(): T => Token = { value: T =>
    validators.foreach { v =>
      if (!v(value)) throw new IllegalArgumentException(s"Validation failed for $value")
    }

    val normalized = normalizers.foldLeft(value.toString) { (acc, n) => n(acc) }
    Token(normalized, TokenType.STRING, metadata)
  }
}

// ============================================================================
// Module-level convenience functions (Scala replacement for Python free defs)
// ============================================================================

object Tokenizer {
  private val defaultUniversal = new UniversalTokenizer()

  def tokenize(value: Any): Token = defaultUniversal.tokenize(value)

  def tokenizeBatch(values: Iterable[Any]): Iterator[Token] =
    values.iterator.map(tokenize)

  def toToken(value: Tokenizable): String = value.toToken

  def withMetadata(token: Token, kvs: (String, Any)*): Token = token.withMetadata(kvs: _*)
}
