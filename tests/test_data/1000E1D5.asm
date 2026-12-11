; ---- 1000E1D5 ----
?_1560:
    push ecx
    call ?_2957
    add esp, 4
    mov dword [esp+1CH], eax
    test eax, eax
    jnz ?_1561
    push 1
    push ?_5303
    push 12141
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
