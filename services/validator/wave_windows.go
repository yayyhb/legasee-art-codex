// Local WF-02 structural check for canonical mono 8 kHz, 16-bit PCM fixtures.
// The launcher supplies a read-only staged file. Return only a fixed verdict.
package main

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"syscall"
)

const (
	rejected = 40
	ioFailed = 41
)

func validate(path string) int {
	name, err := syscall.UTF16PtrFromString(path)
	if err != nil {
		return ioFailed
	}
	file, err := syscall.CreateFile(name, syscall.GENERIC_READ, syscall.FILE_SHARE_READ,
		nil, syscall.OPEN_EXISTING, syscall.FILE_FLAG_OPEN_REPARSE_POINT, 0)
	if err != nil {
		return ioFailed
	}
	defer syscall.CloseHandle(file)
	var info syscall.ByHandleFileInformation
	if err = syscall.GetFileInformationByHandle(file, &info); err != nil {
		return ioFailed
	}
	size := info.FileSizeLow
	if info.FileAttributes&(syscall.FILE_ATTRIBUTE_DIRECTORY|syscall.FILE_ATTRIBUTE_REPARSE_POINT) != 0 ||
		info.FileSizeHigh != 0 || size < 46 || size > 1<<20 || size%2 != 0 {
		return rejected
	}
	var header [44]byte
	var n uint32
	if err = syscall.ReadFile(file, header[:], &n, nil); err != nil || n != 44 {
		return ioFailed
	}
	le := binary.LittleEndian
	if string(header[:4]) != "RIFF" || le.Uint32(header[4:8]) != size-8 ||
		string(header[8:16]) != "WAVEfmt " || le.Uint32(header[16:20]) != 16 ||
		le.Uint16(header[20:22]) != 1 || le.Uint16(header[22:24]) != 1 ||
		le.Uint32(header[24:28]) != 8000 || le.Uint32(header[28:32]) != 16000 ||
		le.Uint16(header[32:34]) != 2 || le.Uint16(header[34:36]) != 16 ||
		string(header[36:40]) != "data" || le.Uint32(header[40:44]) != size-44 {
		return rejected
	}
	return 0
}

func main() {
	os.Exit(validate(filepath.Join(filepath.Dir(os.Args[0]), "input.bin")))
}
