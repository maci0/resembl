; ---- 10021AC0 ----
?_4501:
    mov edx, dword [esp+4H]
    mov ecx, dword [esp+8H]
    test edx, 3H
    jnz ?_4505
?_4502: mov eax, dword [edx]
    cmp al, byte [ecx]
    jnz ?_4504
    or al, al
    jz ?_4503
    cmp ah, byte [ecx+1H]
    jnz ?_4504
    or ah, ah
    jz ?_4503
    shr eax, 16
    cmp al, byte [ecx+2H]
    jnz ?_4504
    or al, al
    jz ?_4503
    cmp ah, byte [ecx+3H]
    jnz ?_4504
    add ecx, 4
    add edx, 4
    or ah, ah
    jnz ?_4502
ALIGN 8
?_4503: xor eax, eax
    ret
ALIGN 4
?_4504: sbb eax, eax
    shl eax, 1
    inc eax
    ret
ALIGN 4
?_4505: test edx, 1H
    jz ?_4506
    mov al, byte [edx]
    inc edx
    cmp al, byte [ecx]
    jnz ?_4504
    inc ecx
    or al, al
    jz ?_4503
    test edx, 2H
    jz ?_4502
?_4506: mov ax, word [edx]
    add edx, 2
    cmp al, byte [ecx]
    jnz ?_4504
    or al, al
    jz ?_4503
    cmp ah, byte [ecx+1H]
    jnz ?_4504
    or ah, ah
    jz ?_4503
    add ecx, 2
    jmp ?_4502
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    push ebp
    mov ebp, esp
    push esi
    xor eax, eax
    push eax
    push eax
    push eax
    push eax
    push eax
    push eax
    push eax
    push eax
    mov edx, dword [ebp+0CH]
ALIGN 4
?_4507: mov al, byte [edx]
    or al, al
    jz ?_4508
    inc edx
    bts dword [esp], eax
    jmp ?_4507
