; ---- 1000EC00 ----
?_1658:
    sub esp, 12
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+20H]
    mov eax, dword [edi+10H]
    push eax
    push edi
    call ?_1389
    mov ecx, dword [edi+14H]
    mov dword [edi+10H], eax
    push ecx
    push edi
    call ?_1389
    mov ebx, dword [edi+1CH]
    add esp, 16
    cmp ebx, 4
    mov dword [edi+14H], eax
    jne ?_1674
    mov edi, dword [edi+24H]
    test edi, edi
    jbe ?_1663
    cmp edi, ebx
    jnc ?_1659
    test edi, edi
    jbe ?_1663
    cmp edi, ebx
    jnz ?_1660
?_1659: mov dword [esp+20H], 40
    mov dword [esp+14H], -115
    mov dword [esp+10H], -20
    mov dword [esp+18H], 3
    jmp ?_1664
?_1660: cmp edi, 3
    jnz ?_1661
    mov dword [esp+20H], 55
    mov dword [esp+14H], -105
    mov dword [esp+10H], -16
    mov dword [esp+18H], 5
    jmp ?_1664
?_1661: cmp edi, 2
    jnz ?_1662
    mov dword [esp+20H], 70
    mov dword [esp+14H], -95
    mov dword [esp+10H], -12
    mov dword [esp+18H], 7
    jmp ?_1664
?_1662: cmp edi, 1
    jnz ?_1663
    mov dword [esp+20H], 85
    mov dword [esp+14H], -85
    mov dword [esp+10H], -8
    mov dword [esp+18H], 9
    jmp ?_1664
?_1663: mov dword [esp+20H], 100
    mov dword [esp+14H], -75
    mov dword [esp+10H], -5
    mov dword [esp+18H], 11
?_1664: xor edi, edi
    mov ebx, ?_5632
    mov edx, ?_5674
?_1665: xor ecx, ecx
    mov esi, ?_5632
?_1666: movsx eax, byte [edx+ecx]
    cmp edi, ecx
    jz ?_1673
    cmp word [ebx], -1
    jz ?_1673
    cmp word [esi], -1
    jz ?_1673
    cmp eax, dword [esp+20H]
    jle ?_1667
    mov ebp, dword [esp+10H]
    jmp ?_1668
?_1667: cmp eax, dword [esp+14H]
    jge ?_1669
    mov ebp, dword [esp+18H]
?_1668: add eax, ebp
?_1669: cmp eax, -127
    jle ?_1670
    cmp eax, 127
    jge ?_1671
    jmp ?_1672
?_1670: mov eax, 4294967169
    jmp ?_1672
?_1671: mov eax, 127
?_1672: mov byte [edx+ecx], al
?_1673: add esi, 540
    inc ecx
    cmp esi, ?_5656
    jl ?_1666
    add edx, 768
    inc edi
    add ebx, 540
    cmp edx, ?_5677
    jl ?_1665
    jmp ?_1696
?_1674: xor ecx, ecx
    mov edx, ?_5634
?_1675: cmp dword [edx], eax
    jz ?_1677
    add edx, 540
    inc ecx
    cmp edx, ?_5658
    jc ?_1675
?_1676: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 12
    ret
?_1677: cmp ecx, 768
    jnc ?_1676
    lea eax, [ecx+ecx*2]
    mov ebp, 65535
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    shl eax, 2
    cmp word [?_5632+eax], bp
    jz ?_1676
    cmp ebx, 3
    jnz ?_1680
    mov ebp, dword [?_5655+eax]
    mov esi, ?_5634
    lea ebx, [?_5691+ecx]
?_1678: cmp dword [esi], ebp
    jz ?_1679
    movsx edx, byte [ebx]
    mov dword [esp+20H], edx
    fild dword [esp+20H]
    fmul dword [edi+20H]
    call ?_3298
    mov byte [ebx], al
?_1679: add esi, 540
    add ebx, 768
    cmp esi, ?_5658
    jl ?_1678
    jmp ?_1696
?_1680: mov esi, dword [edi+10H]
    xor eax, eax
    mov edx, ?_5634
?_1681: cmp dword [edx], esi
    jz ?_1682
    add edx, 540
    inc eax
    cmp edx, ?_5658
    jc ?_1681
    pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 12
    ret
?_1682: cmp eax, 768
    jnc ?_1676
    lea edx, [eax+eax*2]
    lea edx, [edx+edx*4]
    lea edx, [edx+edx*8]
    cmp word [?_5632+edx*4], bp
    je ?_1676
    cmp ebx, 2
    jnz ?_1685
    lea eax, [eax+eax*2]
    shl eax, 8
    add ecx, eax
    movsx edx, byte [?_5674+ecx]
    mov byte [?_5691+ecx], 0
    mov eax, dword [edi+18H]
    add eax, edx
    cmp eax, -127
    jl ?_1683
    cmp eax, 127
    jge ?_1684
    mov byte [?_5674+ecx], al
    jmp ?_1696
?_1683: mov eax, 4294967169
    mov byte [?_5674+ecx], al
    jmp ?_1696
?_1684: mov eax, 127
    mov byte [?_5674+ecx], al
    jmp ?_1696
?_1685: cmp ebx, 1
    jnz ?_1692
    lea eax, [eax+eax*2]
    mov esi, dword [edi+18H]
    shl eax, 8
    add ecx, eax
    movsx eax, byte [?_5674+ecx]
    add eax, esi
    cmp eax, -127
    jl ?_1686
    cmp eax, 127
    jge ?_1687
    jmp ?_1688
?_1686: mov eax, 4294967169
    jmp ?_1688
?_1687: mov eax, 127
?_1688: mov byte [?_5674+ecx], al
    mov edx, dword [edi+18H]
    test edx, edx
    jl ?_1689
    cdq
    sub eax, edx
    sar eax, 1
?_1689: movsx edx, byte [?_5691+ecx]
    add eax, edx
    cmp eax, -127
    jl ?_1690
    cmp eax, 127
    jge ?_1691
    mov byte [?_5691+ecx], al
    jmp ?_1696
?_1690: mov eax, 4294967169
    mov byte [?_5691+ecx], al
    jmp ?_1696
?_1691: mov eax, 127
    mov byte [?_5691+ecx], al
    jmp ?_1696
?_1692: test ebx, ebx
    jnz ?_1696
    lea eax, [eax+eax*2]
    shl eax, 8
    movsx edx, byte [?_5674+eax+ecx]
    lea ecx, [?_5674+eax+ecx]
    mov eax, dword [edi+18H]
    add eax, edx
    cmp eax, -127
    jl ?_1693
    cmp eax, 127
    jge ?_1694
    jmp ?_1695
?_1693: mov eax, 4294967169
    jmp ?_1695
?_1694: mov eax, 127
?_1695: mov byte [ecx], al
?_1696: mov eax, dword [esp+24H]
    test eax, eax
    jz ?_1697
    mov byte [eax], 1
?_1697: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 12
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
