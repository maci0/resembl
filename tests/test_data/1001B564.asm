; ---- 1001B564 ----
?_3298:
    push ebp
    mov ebp, esp
    add esp, -12
    fwait
    fnstcw word [ebp-2H]
    fwait
    mov ax, word [ebp-2H]
    or ah, 0CH
    mov word [ebp-4H], ax
    fldcw word [ebp-4H]
    fistp qword [ebp-0CH]
    fldcw word [ebp-2H]
    mov eax, dword [ebp-0CH]
    mov edx, dword [ebp-8H]
    leave
    ret
