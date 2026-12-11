; ---- 10011940 ----
?_2029:
    sub esp, 20
    lea ecx, [esp+18H]
    push ebx
    push ebp
    mov ebp, dword [esp+20H]
    push esi
    mov eax, dword [ebp]
    push eax
    push ecx
    push 0
    push 0
    call ?_2425
    mov eax, dword [esp+34H]
    add esp, 16
    test eax, eax
    jnz ?_2030
    pop esi
    pop ebp
    mov eax, 4294967290
    pop ebx
    add esp, 20
    ret
