import java.nio.charset.Charset
import java.time.{LocalDate, LocalDateTime}
import java.time.format.DateTimeFormatter
import scala.math.BigDecimal.RoundingMode

sealed trait TokenType { def value: String }
object TokenType {
  case object STRING extends TokenType { override val value: String = "string" }
  case object NUMERIC extends TokenType { override val value: String = "numeric" }
  case object TEMPORAL extends TokenType { override val value: String = "temporal" }
  case object STRUCTURED extends TokenType { override val value: String = "structured" }
  case object BINARY extends TokenType { override val value: String = "binary" }
  case object NULL extends TokenType { override val value: String = "null" }
}

final case class Token(
  value: String,
  tokenType: TokenType,
  metadata: Map[String, Any] = Map.empty
) {
  def withMetadata(extra: Map[String, Any]): Token = ***REDACTED*** = metadata ++ extra)
}

trait Tokenizable {
  def toToken: ***REDACTED***
}

abstract class BaseTokenizer[-T] {
  def tokenize(value: T): Token

  def tokenizeBatch(values: Iterable[T]): Iterator[Token] = values.iterator.map(tokenize)
}

final class StringTokenizer(
  val encoding: String = "UTF-8",
  normalizer: String => String = identity
) extends BaseTokenizer[Any] {

  override def tokenize(value: Any): Token = ***REDACTED***
    val strValue = value match {
      case null => throw new IllegalArgumentException("StringTokenizer cannot tokenize null")
      case s: String => s
      case bytes: Array[Byte] => new String(bytes, Charset.forName(encoding))
      case other => throw new IllegalArgumentException(s"StringTokenizer cannot tokenize ${other.getClass.getName}")
    }

    Token(normalizer(strValue), TokenType.STRING)
  }
}

final class NumericTokenizer(
  val precision: Int = 6,
  val formatOptions: Map[String, Any] = Map.empty
) extends BaseTokenizer[Any] {

  private def formatDecimal(d: BigDecimal): String =
    d.setScale(precision, RoundingMode.HALF_UP).toString

  private def formatDouble(d: Double): String =
    BigDecimal(d).setScale(precision, RoundingMode.HALF_UP).toString

  override def tokenize(value: Any): Token = ***REDACTED***
    val (strValue, originalType) = value match {
      case i: Int => (i.toString, "Integer")
      case l: Long => (l.toString, "Long")
      case s: Short => (s.toString, "Short")
      case d: Double => (formatDouble(d), "Double")
      case f: Float => (formatDouble(f.toDouble), "Float")
      case bd: BigDecimal => (formatDecimal(bd), "BigDecimal")
      case jbd: java.math.BigDecimal => (formatDecimal(BigDecimal(jbd)), "BigDecimal")
      case other => throw new IllegalArgumentException(s"NumericTokenizer cannot tokenize ${other.getClass.getName}")
    }

    Token(strValue, TokenType.NUMERIC, Map("original_type" -> originalType))
  }
}

final class TemporalTokenizer(formatStr: Option[String] = None) extends BaseTokenizer[Any] {
  private val isoFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss")
  private val dateFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd")

  override def tokenize(value: Any): Token = ***REDACTED***
    val formatter = formatStr
      .map(DateTimeFormatter.ofPattern)
      .getOrElse {
        value match {
          case _: LocalDateTime => isoFormatter
          case _: LocalDate => dateFormatter
          case other => throw new IllegalArgumentException(s"TemporalTokenizer cannot tokenize ${other.getClass.getName}")
        }
      }

    val strValue = value match {
      case dt: LocalDateTime => dt.format(formatter)
      case d: LocalDate => d.format(formatter)
      case other => throw new IllegalArgumentException(s"TemporalTokenizer cannot tokenize ${other.getClass.getName}")
    }

    Token(strValue, TokenType.TEMPORAL)
  }
}

final class UniversalTokenizer {
  private val stringTokenizer = new StringTokenizer()
  private val numericTokenizer = new NumericTokenizer()
  private val temporalTokenizer = new TemporalTokenizer()

  def tokenize(value: Any): Token = ***REDACTED***
    if (value == null) return Token("NULL", TokenType.NULL)

    value match {
      case t: Tokenizable => Token(t.toToken, TokenType.STRUCTURED)

      case s: String => stringTokenizer.tokenize(s)
      case b: Array[Byte] => stringTokenizer.tokenize(b)

      case _: Int | _: Long | _: Short | _: Double | _: Float | _: BigDecimal | _: java.math.BigDecimal =>
        numericTokenizer.tokenize(value)

      case _: LocalDateTime | _: LocalDate => temporalTokenizer.tokenize(value)

      case other => Token(other.toString, TokenType.STRING, Map("fallback" -> true))
    }
  }

  def tokenizeBatch(values: Iterable[Any]): List[Token] = values.iterator.map(tokenize).toList
}

final class WhitespaceTokenizer(
  val lowercase: Boolean = false,
  val minLength: Int = 0,
  val maxLength: Option[Int] = None,
  val stripPunctuation: Boolean = false
) {
  private val punctuation: Set[Char] = Set('.', ',', '!', '?', ';', ':', '\'', '"', '(', ')', '[', ']', '{', '}')

  private def processToken(word0: String): Option[String] = {
    val stripped =
      if (!stripPunctuation) word0
      else word0.dropWhile(punctuation.contains).reverse.dropWhile(punctuation.contains).reverse

    val cased = if (lowercase) stripped.toLowerCase else stripped

    if (cased.length < minLength) None
    else {
      val limited = maxLength match {
        case Some(m) if cased.length > m => cased.take(m)
        case _ => cased
      }
      if (limited.nonEmpty) Some(limited) else None
    }
  }

  def tokenize(text: String): List[Token] = {
    val words = text.split("\\s+").toList.filter(_.nonEmpty)

    words.zipWithIndex.flatMap { case (word, idx) =>
      processToken(word).map { processed =>
        Token(
          value = processed,
          tokenType = TokenType.STRING,
          metadata = Map("position" -> idx, "original" -> word)
        )
      }
    }
  }

  def tokenizeToStrings(text: String): List[String] = tokenize(text).map(_.value)

  def tokenizeWithPositions(text: String): List[(String, Int, Int)] = {
    val words = text.split("\\s+").toList.filter(_.nonEmpty)

    var currentPos = 0
    val result = List.newBuilder[(String, Int, Int)]

    words.foreach { word =>
      val start = text.indexOf(word, currentPos)
      val end = start + word.length

      processToken(word).foreach { processed =>
        result += ((processed, start, end))
      }

      currentPos = end
    }

    result.result()
  }

  def countTokens(text: String): Int = tokenize(text).length
}

final class TokenizerBuilder[T] private (
  normalizers: Vector[String => String],
  validators: Vector[T => Boolean],
  metadata: Map[String, Any]
) {

  def this() = this(Vector.empty, Vector.empty, Map.empty)

  def withNormalizer(normalizer: String => String): TokenizerBuilder[T] =
    new TokenizerBuilder(normalizers :+ normalizer, validators, metadata)

  def withValidator(validator: T => Boolean): TokenizerBuilder[T] =
    new TokenizerBuilder(normalizers, validators :+ validator, metadata)

  def withMetadata(extra: Map[String, Any]): TokenizerBuilder[T] =
    new TokenizerBuilder(normalizers, validators, metadata ++ extra)

  def build(): T => Token = ***REDACTED*** value: T =>
    validators.foreach { v =>
      if (!v(value)) throw new IllegalArgumentException(s"Validation failed for $value")
    }

    val normalized = normalizers.foldLeft(value.toString) { (acc, n) => n(acc) }
    Token(normalized, TokenType.STRING, metadata)
  }
}

object TokenizerImplicits {
  private val universal = new UniversalTokenizer()

  implicit final class ToTokenOps[A](private val value: A) extends AnyVal {
    def toToken: ***REDACTED*** = universal.tokenize(value.asInstanceOf[Any])
  }
}

object tokenize {
  private val universal = new UniversalTokenizer()
  def apply(value: Any): Token = ***REDACTED***
}

object tokenizeBatch {
  private val universal = new UniversalTokenizer()
  def apply(values: Iterable[Any]): List[Token] = universal.tokenizeBatch(values)
}
