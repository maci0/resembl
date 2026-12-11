; ---- 100124AA ----
?_2087:
    mov eax, dword [edi]
    push esi
    push 1
    lea ecx, [edi+4H]
    push 1
    push ecx
    mov dword [?_5338], eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2088
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
