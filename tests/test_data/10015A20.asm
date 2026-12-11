; ---- 10015A20 ----
?_2394:
    push ?_5410
    push 43264
    call ?_0640
    mov edi, eax
    mov ecx, 10816
    xor eax, eax
    mov dword [?_5690], edi
    rep stosd
    mov eax, dword [?_5690]
    add esp, 8
    test eax, eax
    jnz ?_2395
    pop edi
    pop esi
    mov eax, 4294967294
    pop ebx
    add esp, 520
    ret
